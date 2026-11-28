"""Project-scoped, driver-level indexing benchmark. See README.md."""
import argparse
import csv
import hashlib
import importlib.metadata
import json
import os
import platform
import secrets
import shutil
import socket
import statistics
import subprocess
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

from read_specs import EXPECTED_ROWS, MVI_SESSION_SQL, READ_SPECS, index_keys
from verify_dataset import ROOT, verify

HERE = Path(__file__).resolve().parent
DB = 'benchmark_db'
BATCH = 1000
if not __debug__:
    raise RuntimeError('Run without -O: dataset and safety assertions must stay enabled.')


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, default=str), encoding='utf-8')


def command(args, check=True):
    p = subprocess.run(args, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=600)
    if check and p.returncode:
        raise RuntimeError(f'{args[:3]}: {p.stderr}')
    return dict(command=args, returncode=p.returncode, stdout=p.stdout, stderr=p.stderr)


def compose(*args):
    return command(['docker', 'compose', '--project-directory', str(HERE), '-f', str(HERE / 'docker-compose.yml'), *args])


def init():
    path = HERE / '.env'
    if not path.exists():
        path.write_text('BENCH_PASSWORD=' + secrets.token_hex(24) + '\n', encoding='utf-8')


def password():
    for line in (HERE / '.env').read_text().splitlines():
        if line.startswith('BENCH_PASSWORD='):
            return line.partition('=')[2]
    raise RuntimeError('BENCH_PASSWORD missing; run init')


class Engines:
    def __init__(self):
        import pymysql
        from pymongo import MongoClient
        self.sql = pymysql.connect(host='127.0.0.1', port=13306, user='bench', password=password(), database=DB, autocommit=True, charset='utf8mb4', connect_timeout=5, cursorclass=pymysql.cursors.DictCursor)
        self.client = MongoClient('127.0.0.1', 27018, username='bench', password=password(), serverSelectionTimeoutMS=5000)
        self.mongo = self.client[DB]
        self.client.admin.command('ping')

    def q(self, query, params=None):
        with self.sql.cursor() as c:
            c.execute(query, params)
            return c.fetchall()

    def close(self):
        self.sql.close()
        self.client.close()

    def guard(self, table):
        assert DB == 'benchmark_db' and table in ('products', 'products_write')
        assert self.q('SELECT DATABASE() AS db')[0]['db'] == DB
        assert self.mongo.name == DB

    def indexes(self, engine, table='products'):
        self.guard(table)
        if engine == 'mysql':
            return self.q(f'SHOW INDEX FROM {table}')
        return list(self.mongo[table].list_indexes())

    def configure(self, engine, keys, table='products'):
        self.guard(table)
        if engine == 'mysql':
            names = {i['Key_name'] for i in self.indexes(engine, table)} - {'PRIMARY'}
            for name in names:
                assert name.startswith('bench_'), f'Unowned index: {name}'
                self.q(f'ALTER TABLE {table} DROP INDEX `{name}`')
            for i, key in enumerate(keys):
                self.q(f'CREATE INDEX bench_{i} ON {table} ({key})')
            self.q(f'ANALYZE TABLE {table}')
        else:
            for idx in self.indexes(engine, table):
                if idx['name'] != '_id_':
                    assert idx['name'].startswith('bench_'), f'Unowned index: {idx}'
                    self.mongo[table].drop_index(idx['name'])
            for i, key in enumerate(keys):
                self.mongo[table].create_index(key, name=f'bench_{i}')

    def fresh(self, engine, table):
        self.guard(table)
        if engine == 'mysql':
            self.q(f'DROP TABLE IF EXISTS {table}')
            schema = (ROOT / 'mysql_schema.sql').read_text()
            ddl = schema[schema.index('CREATE TABLE products'):].strip().rstrip(';')
            self.q(ddl.replace('CREATE TABLE products', f'CREATE TABLE {table}', 1))
        else:
            self.mongo.drop_collection(table)
            self.mongo.create_collection(table)

    def load(self, engine, table, limit=100000):
        self.guard(table)
        # Parsing is outside insertion timing; identical ordered batches per engine.
        if engine == 'mysql':
            with (ROOT / 'products.csv').open(newline='', encoding='utf-8') as f:
                rows = [tuple(r.values()) for _, r in zip(range(limit), csv.DictReader(f))]
            query = f'INSERT INTO {table} VALUES (' + ','.join(['%s'] * 10) + ')'
        else:
            from bson import json_util
            with (ROOT / 'products.ndjson').open(encoding='utf-8') as f:
                rows = [json_util.loads(line) for _, line in zip(range(limit), f)]
        start = time.perf_counter_ns()
        for offset in range(0, len(rows), BATCH):
            batch = rows[offset:offset + BATCH]
            if engine == 'mysql':
                with self.sql.cursor() as c:
                    c.executemany(query, batch)
            else:
                self.mongo[table].insert_many(batch, ordered=True)
        return (time.perf_counter_ns() - start) / 1e6

    def verify_loaded(self, baseline=False):
        result = {}
        expected = json.loads((ROOT / 'distribution_summary.json').read_text())
        for engine in ('mysql', 'mongodb'):
            if engine == 'mysql':
                count = self.q('SELECT COUNT(*) AS n FROM products')[0]['n']
                groups = {field: {r[field]: r['n'] for r in self.q(f'SELECT {field}, COUNT(*) AS n FROM products GROUP BY {field}')} for field in ('status', 'category')}
                samples = self.q('SELECT * FROM products WHERE id IN (1,54321,100000) ORDER BY id')
                e2 = self.q("SELECT COUNT(*) AS n FROM products WHERE category='Electronics' AND price BETWEEN 100 AND 200")[0]['n']
                gaming = self.q("SELECT COUNT(*) AS n FROM products WHERE 'gaming' MEMBER OF(tags)")[0]['n']
            else:
                col = self.mongo.products
                count = col.count_documents({})
                groups = {field: {r['_id']: r['n'] for r in col.aggregate([{'$group': {'_id': '$' + field, 'n': {'$sum': 1}}}])} for field in ('status', 'category')}
                samples = list(col.find({'_id': {'$in': [1,54321,100000]}}).sort('_id', 1))
                e2 = col.count_documents({'category': 'Electronics', 'price': {'$gte': 100, '$lte': 200}})
                gaming = col.count_documents({'tags': 'gaming'})
            assert count == 100000 and len(samples) == 3
            assert groups['status'] == expected['status_counts']
            assert groups['category'] == expected['category_counts']
            assert e2 == expected['electronics_price_100_200'] and gaming == expected['tag_counts']['gaming']
            indexes = self.indexes(engine)
            if baseline:
                assert {i['Key_name'] for i in indexes} == {'PRIMARY'} if engine == 'mysql' else len(indexes) == 1
            result[engine] = dict(count=count, groups=groups, samples=samples, indexes=indexes, e2=e2, gaming=gaming)
        for a, b in zip(result['mysql']['samples'], result['mongodb']['samples']):
            assert a['id'] == b['_id']
            for field in ('sku', 'name', 'category', 'status', 'description'):
                assert a[field] == b[field]
            for field in ('price', 'rating'):
                assert float(a[field]) == b[field]
            assert json.loads(a['tags']) == b['tags']
            assert a['created_at'] == b['created_at']
        result['status'] = 'PASS'
        return result

    def reset(self):
        input_check = verify()  # Must precede destructive operations.
        for engine in ('mysql', 'mongodb'):
            self.fresh(engine, 'products')
            self.load(engine, 'products')
        return dict(input=input_check, loaded=self.verify_loaded(baseline=True))


def environment(e=None):
    sources = list(HERE.glob('*.py')) + [HERE / 'docker-compose.yml', HERE / 'requirements.txt']
    data = dict(captured_utc=datetime.now(timezone.utc).isoformat(), python=sys.version, platform=platform.platform(), architecture=platform.machine(), logical_cpu_count=os.cpu_count(), disk=shutil.disk_usage(ROOT)._asdict(), docker=command(['docker', 'version'], False), docker_info=command(['docker', 'info', '--format', '{{json .}}'], False), packages={n: importlib.metadata.version(n) for n in ('PyMySQL', 'pymongo', 'cryptography', 'cffi', 'pycparser', 'dnspython')}, source_sha256={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sources})
    data['host_hardware'] = command(['powershell', '-NoProfile', '-Command', "Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,NumberOfLogicalProcessors | ConvertTo-Json; Get-CimInstance Win32_OperatingSystem | Select-Object TotalVisibleMemorySize | ConvertTo-Json; Get-Volume | Select-Object DriveLetter,FileSystem,Size,SizeRemaining | ConvertTo-Json"], False)
    data['hardware_limit'] = 'CIM access may be denied; retain errors, do not infer host RAM from Docker VM RAM.'
    if e:
        data['mysql_version'] = e.q('SELECT VERSION() AS version')
        data['mysql_config'] = e.q("SHOW VARIABLES WHERE Variable_name IN ('version_compile_machine','innodb_buffer_pool_size','innodb_flush_log_at_trx_commit','sync_binlog','innodb_page_size','optimizer_switch','character_set_server','collation_server')")
        data['mysql_engine'] = e.q("SHOW TABLE STATUS WHERE Name='products'")
        data['mongodb_build'] = e.client.admin.command('buildInfo')
        data['mongodb_config'] = e.client.admin.command('getCmdLineOpts')
        mongo_status = e.client.admin.command('serverStatus')
        data['mongodb_storage'] = mongo_status['storageEngine']
        data['mongodb_wiredtiger_cache_max_bytes'] = mongo_status.get('wiredTiger', {}).get('cache', {}).get('maximum bytes configured')
        data['mysql_filesystem'] = compose('exec', '-T', 'mysql', 'df', '-T', '/var/lib/mysql')
        data['mongodb_filesystem'] = compose('exec', '-T', 'mongodb', 'df', '-T', '/data/db')
        from pymongo.errors import OperationFailure
        try:
            data['mongodb_write_concern'] = e.client.admin.command('getDefaultRWConcern')
        except OperationFailure as ex:
            data['mongodb_write_concern'] = dict(command='getDefaultRWConcern', unavailable=ex.details, client_options=e.mongo.write_concern.document)
        ids = compose('ps', '-q')['stdout'].split()
        data['containers'] = []
        data['image_locks'] = {}
        for cid in ids:
            c = json.loads(command(['docker', 'inspect', cid])['stdout'])[0]
            im = json.loads(command(['docker', 'image', 'inspect', c['Image']])['stdout'])[0]
            service = c['Config']['Labels']['com.docker.compose.service']
            data['containers'].append(dict(service=service, image=c['Config']['Image'], image_id=c['Image'], repo_digests=im['RepoDigests'], architecture=im['Architecture'], os=im['Os']))
            data['image_locks'][service] = (im['RepoDigests'] or [c['Image']])[0]
    return data


def read_case(e, folder, experiment, engine, name, sql, find, keys, live=None, display_rows=5):
    raw = folder / experiment.lower() / engine / name / 'raw'
    raw.mkdir(parents=True)
    if live:
        live('configuration', dict(experiment=experiment, dbms=engine, configuration=name, query=sql if engine == 'mysql' else dict(filter=find[0], projection=find[1], sort=find[2], limit=find[3]), index_definitions=keys))
    save(raw / 'indexes_before.json', e.indexes(engine))
    e.configure(engine, keys)
    indexes = e.indexes(engine)
    save(raw / 'indexes.json', indexes)
    if live:
        live('SHOW INDEX FROM products' if engine == 'mysql' else 'db.products.getIndexes()', indexes)
    count = e.q('SELECT COUNT(*) AS n FROM products')[0]['n'] if engine == 'mysql' else e.mongo.products.count_documents({})
    assert count == 100000
    filt, proj, sort, limit = find
    preview = []
    def execute():
        nonlocal preview
        if engine == 'mysql':
            rows = e.q(sql)
            if live:
                preview = rows if display_rows is None else rows[:display_rows]
            return len(rows)
        cursor = e.mongo.products.find(filt, proj)
        if sort:
            cursor = cursor.sort(sort)
        if limit:
            cursor = cursor.limit(limit)
        if not live:
            return sum(1 for _ in cursor)
        preview = []
        n = 0
        for n, doc in enumerate(cursor, 1):
            if display_rows is None or len(preview) < display_rows:
                preview.append(doc)
        return n
    if engine == 'mysql':
        plan = e.q('EXPLAIN ' + sql)
        save(raw / 'explain.json', plan)
        json_plan = e.q('EXPLAIN FORMAT=JSON ' + sql)
        save(raw / 'explain_format_json.json', json_plan)
        analyzed = e.q('EXPLAIN ANALYZE ' + sql)
        save(raw / 'explain_analyze.json', analyzed)
        if live:
            live('EXPLAIN', plan)
            # Preserve the server's actual multiline iterator tree.
            live('EXPLAIN ANALYZE', '\n'.join(str(v) for row in analyzed for v in row.values()))
            live('EXPLAIN FORMAT=JSON', json_plan[0]['EXPLAIN'])
        plan_summary = dict(chosen_index=plan[0].get('key'), access_type=plan[0].get('type'), estimated_rows=plan[0].get('rows'), extra=plan[0].get('Extra'), actual_iterator_output=analyzed)
        metrics = dict(rows_examined=None, keys_examined=None, docs_examined=None)
    else:
        cmd = dict(find='products', filter=filt)
        if proj is not None:
            cmd['projection'] = proj
        if sort:
            cmd['sort'] = dict(sort)
        if limit:
            cmd['limit'] = limit
        plan = e.mongo.command('explain', cmd, verbosity='executionStats')
        save(raw / 'explain_executionStats.json', plan)
        if live:
            live('explain("executionStats") - complete response', plan)
        stages, idx = set(), set()
        def walk(x):
            if isinstance(x, dict):
                if 'stage' in x: stages.add(x['stage'])
                if 'indexName' in x: idx.add(x['indexName'])
                for v in x.values(): walk(v)
            elif isinstance(x, list):
                for v in x: walk(v)
        walk(plan['queryPlanner']['winningPlan'])
        stats = plan['executionStats']
        plan_summary = dict(stages=sorted(stages), index_names=sorted(idx), nReturned=stats['nReturned'], executionTimeMillis=stats['executionTimeMillis'])
        metrics = dict(rows_examined=None, keys_examined=stats['totalKeysExamined'], docs_examined=stats['totalDocsExamined'])
    if live:
        live('warmup', 'Executing the exact query 3 times; discarded timings.')
    for _ in range(3): execute()
    timings, counts = [], []
    for i in range(7):
        start = time.perf_counter_ns()
        n = execute()
        ms = (time.perf_counter_ns() - start) / 1e6
        timings.append(ms)
        counts.append(n)
        save(raw / f'measured_{i+1}.json', dict(wall_ms=ms, result_count=n, clock='perf_counter_ns', includes='driver execution, transfer and complete consumption'))
        if live:
            live(f'measured query {i+1}/7', dict(wall_ms=ms, result_count=n))
            if i == 0:
                save(raw / 'query_result_display.json', dict(measured_query=1, shown=len(preview), total=n, rows=preview))
                live(f'raw rows from measured query 1: showing {len(preview)} of {n} (entire result consumed)', preview)
    assert len(set(counts)) == 1
    result = dict(experiment=experiment, dbms=engine, configuration=name, status='COMPLETED', query=sql if engine == 'mysql' else dict(filter=filt, projection=proj, sort=sort, limit=limit), indexes=indexes, warmup_runs=3, measured_runs=7, timings_ms=timings, median_ms=statistics.median(timings), min_ms=min(timings), max_ms=max(timings), result_count=counts[0], plan_summary=plan_summary, **metrics, notes=['MySQL rows_examined has no fabricated cross-engine equivalent; actual rows/time/loops remain in EXPLAIN ANALYZE text.', 'Warm client-consumed wall time; server plan timings are separate observations.'])
    save(raw.parent / 'summary.json', result)
    return result


def run_experiment(e, folder, number, live=None, display_rows=5, engines=('mysql', 'mongodb')):
    if number == 5:
        return write_experiment(e, folder, live=live, engines=engines)
    records = []
    for engine in engines:
        if number == 6:
            for status, expected in [('DRAFT',1000), ('DISCONTINUED',4000), ('INACTIVE',15000), ('ACTIVE',80000)]:
                sql = f"SELECT * FROM products WHERE status = '{status}'"
                keys = ['status'] if engine == 'mysql' else [[('status', 1)]]
                r = read_case(e, folder, 'E6', engine, status, sql, ({'status': status}, None, None, 0), keys, live, display_rows)
                assert r['result_count'] == expected
                records.append(r)
            continue
        sql, find, configs = READ_SPECS[number]
        if engine == 'mysql' and number == 7:
            version = e.q('SELECT VERSION() AS v')[0]['v']
            import re
            nums = tuple(map(int, re.match(r'(\d+)\.(\d+)\.(\d+)', version).groups()))
            if nums < (8,0,17):
                r = dict(experiment='E7', dbms=engine, configuration='array_index', status='BLOCKED', reason=f'MVI requires MySQL >=8.0.17; installed {version}')
                save(folder / 'e7' / engine / 'array_index' / 'summary.json', r)
                if live: live('BLOCKED', r)
                records.append(r)
                continue
            # CAST string arrays requires a supported binary collation.
            e.q(MVI_SESSION_SQL)
        for name, fields in configs:
            keys = index_keys(number, engine, fields)
            raw = folder / f'e{number}' / engine / name / 'raw'
            save(raw.parent / 'configuration.json', dict(mysql_sql=sql, mongo_find=find, index_definitions=keys, index_commands=[f'CREATE INDEX bench_{i} ON products ({k})' for i,k in enumerate(keys)] if engine == 'mysql' else keys))
            r = read_case(e, folder, f'E{number}', engine, name, sql, find, keys, live, display_rows)
            expected = EXPECTED_ROWS[number]
            assert r['result_count'] == expected, (number, engine, name)
            records.append(r)
    return records


def write_experiment(e, folder, live=None, engines=('mysql', 'mongodb')):
    records = []
    for engine in engines:
        baseline = None
        for name, fields in [('baseline', []), ('one_index', ['sku']), ('four_indexes', ['sku','category','price','created_at'])]:
            if live:
                live('configuration', dict(experiment='E5', dbms=engine, configuration=name, secondary_indexes=fields, target='products_write', source_ids=[1,50000], batch_size=BATCH))
            raw = folder / 'e5' / engine / name / 'raw'
            raw.mkdir(parents=True)
            trials = []
            for trial in range(1,6):
                e.fresh(engine, 'products_write')
                keys = fields if engine == 'mysql' else [[(f,1)] for f in fields]
                save(raw / f'trial_{trial}_indexes_before.json', e.indexes(engine, 'products_write'))
                e.configure(engine, keys, 'products_write')
                indexes = e.indexes(engine, 'products_write')
                save(raw / f'trial_{trial}_indexes.json', indexes)
                if live: live(f'trial {trial}/5 indexes BEFORE insertion', indexes)
                try:
                    ms = e.load(engine, 'products_write', 50000)
                except Exception as ex:
                    save(raw / f'trial_{trial}_error.json', dict(error=str(ex), traceback=traceback.format_exc()))
                    raise
                if engine == 'mysql':
                    info = e.q('SELECT COUNT(*) AS n, MIN(id) AS lo, MAX(id) AS hi FROM products_write')[0]
                    assert info == dict(n=50000, lo=1, hi=50000)
                    e.q('ANALYZE TABLE products_write')
                    storage = e.q("SELECT DATA_LENGTH, INDEX_LENGTH, DATA_FREE FROM information_schema.TABLES WHERE TABLE_SCHEMA='benchmark_db' AND TABLE_NAME='products_write'")
                else:
                    col = e.mongo.products_write
                    info = dict(n=col.count_documents({}), lo=col.find_one(sort=[('_id',1)])['_id'], hi=col.find_one(sort=[('_id',-1)])['_id'])
                    assert info == dict(n=50000, lo=1, hi=50000)
                    storage = e.mongo.command('collStats', 'products_write')
                t = dict(trial=trial, wall_ms=ms, record_count=50000, id_bounds=[1,50000], batch_size=BATCH, indexes=indexes, storage=storage, import_errors=[])
                save(raw / f'trial_{trial}.json', t)
                if live: live(f'trial {trial}/5 - complete raw observation', t)
                trials.append(t)
            times = [t['wall_ms'] for t in trials]
            median = statistics.median(times)
            if baseline is None: baseline = median
            r = dict(experiment='E5', dbms=engine, configuration=name, status='COMPLETED', query='ordered insert IDs 1..50000', indexes=indexes, warmup_runs=0, measured_runs=5, timings_ms=times, median_ms=median, min_ms=min(times), max_ms=max(times), write_overhead=median / baseline, result_count=50000, rows_examined=None, keys_examined=None, docs_examined=None, batch_size=BATCH, trials=trials, notes=['Fresh empty products_write per trial. Default durability; client wall time excludes source parsing and index creation.'])
            save(raw.parent / 'summary.json', r)
            records.append(r)
    return records


def report(folder):
    records = [json.loads(p.read_text()) for p in sorted(folder.glob('e*/*/*/summary.json'))]
    save(folder / 'summary.json', records)
    fields = ['experiment', 'dbms', 'configuration', 'status', 'result_count', 'median_ms', 'min_ms', 'max_ms', 'rows_examined', 'keys_examined', 'docs_examined', 'write_overhead']
    with (folder / 'summary.csv').open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore')
        w.writeheader()
        w.writerows(records)
    def render(rows):
        lines = ['OBSERVED: Results below come from saved raw evidence. Times are client wall milliseconds.', '', '| Experiment | Engine | Configuration | Median ms | Count | Plan |', '|---|---|---|---:|---:|---|']
        for r in rows:
            lines.append(f"| {r['experiment']} | {r['dbms']} | {r['configuration']} | {r.get('median_ms')} | {r.get('result_count')} | {json.dumps(r.get('plan_summary', r.get('reason')), default=str)} |")
        lines += ['', *interpretation(rows), '', 'NOT ESTABLISHED: Overall DBMS superiority, physical I/O counts, a universal selectivity threshold, cold-cache behavior, production reliability, or statistical reproducibility. MySQL iterator rows and MongoDB documents/keys are distinct metrics.']
        return '\n'.join(lines) + '\n'
    (folder / 'report.md').write_text(render(records), encoding='utf-8')
    for exp in sorted({r['experiment'] for r in records}):
        (folder / exp.lower() / 'comparison.md').write_text(render([r for r in records if r['experiment'] == exp]), encoding='utf-8')
    return records


def interpretation(rows):
    lines = ['INFERRED: Interpret mechanisms from the observed access paths before timings.']
    for exp in sorted({r['experiment'] for r in rows}):
        for engine in ('mysql', 'mongodb'):
            cases = [r for r in rows if r['experiment'] == exp and r['dbms'] == engine and r['status'] == 'COMPLETED']
            if not cases: continue
            prefix = f'{exp} {engine}: '
            if exp == 'E5':
                lines += ['', prefix + '; '.join(f"{r['configuration']} overhead {r['write_overhead']:.3f}x baseline" for r in cases) + '. Below-baseline values and overlapping trial ranges do not establish a speed benefit; configuration order and host variability were not randomized.']
            elif engine == 'mongodb':
                lines += ['', prefix + '; '.join(f"{r['configuration']} used {','.join(r['plan_summary']['stages'])}, examined {r['keys_examined']} keys / {r['docs_examined']} documents" for r in cases) + '.']
                if exp == 'E4':
                    lines.append('Zero examined documents with index access supports coverage even when client timing is slower. Coverage does not guarantee lower wall time in this run.')
                if exp == 'E6':
                    lines.append('These natural planner choices apply to the tested status values and this environment; they establish no universal threshold.')
            else:
                lines += ['', prefix + '; '.join(f"{r['configuration']} used access {r['plan_summary']['access_type']}, key {r['plan_summary']['chosen_index']}, Extra={r['plan_summary']['extra']}" for r in cases) + '. Actual iterator rows, loops and time are retained in each raw EXPLAIN ANALYZE.']
    return lines


def new_run():
    folder = HERE / 'results' / (datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ') + '-' + secrets.token_hex(3))
    folder.mkdir(parents=True, exist_ok=False)
    return folder


def up():
    init()
    print('Starting project databases (initial image pull can take several minutes)', flush=True)
    print(compose('up', '-d')['stdout'], flush=True)
    deadline = time.monotonic() + 180
    while True:
        try:
            e = Engines(); e.close(); break
        except Exception:
            if time.monotonic() > deadline: raise
            time.sleep(2)


def main():
    p = argparse.ArgumentParser(__doc__)
    p.add_argument('action', choices=['init', 'doctor', 'up', 'down', 'reset', 'verify-data', 'experiment', 'all', 'full', 'report'])
    p.add_argument('--e', type=int, choices=range(1,8))
    p.add_argument('--run', type=Path)
    a = p.parse_args()
    full = a.action == 'full'
    if full:
        a.action = 'all'
    if a.action == 'init':
        init(); return
    if a.action == 'up':
        up()
        return
    if a.action == 'down':
        print(compose('down')['stdout']); return
    if a.action == 'report':
        assert a.run, '--run is required'
        report(a.run); return
    folder = new_run()
    print('Evidence directory:', folder, flush=True)
    e = None
    try:
        save(folder / 'dataset_verification.json', verify())
        if a.action == 'all':
            up()
        if a.action == 'doctor':
            data = environment()
            ports = {}
            for port in (13306,27018):
                with socket.socket() as sock:
                    ports[port] = sock.connect_ex(('127.0.0.1',port)) == 0
            data['ports_occupied'] = ports
            save(folder / 'environment.json', data)
            e = Engines()
            data = environment(e)
            data['ports_occupied'] = ports
            data['e7_capability'] = 'Version recorded; genuine MVI creation/use is tested by E7.'
            save(folder / 'environment.json', data)
        else:
            e = Engines()
            if a.action in ('reset', 'all'):
                save(folder / 'reset_verification.json', e.reset())
            else:
                save(folder / 'loaded_verification.json', e.verify_loaded())
            save(folder / 'environment.json', environment(e))
            if a.action in ('experiment', 'all'):
                assert a.action == 'all' or a.e, '--e required'
                for n in (range(1,8) if a.action == 'all' else [a.e]):
                    print(f'Running E{n}', flush=True)
                    run_experiment(e, folder, n)
                report(folder)
        save(folder / 'run_status.json', dict(status='PASS', action=a.action, experiment=a.e))
    except Exception as ex:
        save(folder / 'run_status.json', dict(status='FAILED', action=a.action, error=str(ex), traceback=traceback.format_exc()))
        raise
    finally:
        if e: e.close()
    if full:
        from supplementary import run as run_supplementary

        # E7 may leave a functional MySQL index that E6b cannot restore.
        print('E1-E7 completed. Reloading canonical products for E5b/E6b.', flush=True)
        run_supplementary(prepare=True)


if __name__ == '__main__':
    main()
