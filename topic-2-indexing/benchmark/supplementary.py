"""E5b randomized blocks and E6b natural versus forced scan; preserve saved runs.

Uses the baseline drivers, schema, import ordering and batch/commit behavior.
Only products_write_e5b is disposable. products data is never modified.
"""
import argparse
import csv
import hashlib
import json
import random
import statistics
import time
import traceback
from pathlib import Path

import bench
from verify_server_digest import verify_all

SEED = 2612026
BASELINE = bench.ROOT / 'evidence/20261024T095013.411115Z-e99a87/environment.public.json'
CONFIGS = {'baseline': [], 'one_index': ['sku'],
           'four_indexes': ['sku', 'category', 'price', 'created_at']}
STATUSES = {'DRAFT': 1000, 'DISCONTINUED': 4000, 'INACTIVE': 15000, 'ACTIVE': 80000}


class SupplementEngines(bench.Engines):
    def guard(self, table):
        assert table in ('products', 'products_write_e5b')
        assert self.q('SELECT DATABASE() AS db')[0]['db'] == bench.DB
        assert self.mongo.name == bench.DB


def snapshot():
    return {str(p.relative_to(bench.ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted((bench.HERE / 'results').rglob('*')) if p.is_file()}


def describe(values):
    q1, _, q3 = statistics.quantiles(values, n=4, method='inclusive')
    return dict(timings_ms=values, median_ms=statistics.median(values),
                q1_ms=q1, q3_ms=q3, iqr_ms=q3-q1, min_ms=min(values), max_ms=max(values))


def write_blocks(e, folder, blocks):
    rng = random.Random(SEED)
    orders = []
    for block in range(1, blocks + 1):
        order = list(CONFIGS)
        rng.shuffle(order)
        orders.append(dict(block=block, order=order))
    bench.save(folder / 'e5b/design.json', dict(seed=SEED, blocks=blocks, orders=orders,
               quantiles='statistics.quantiles(method=inclusive)', batch_size=bench.BATCH,
               target='products_write_e5b', engine_order=['mysql', 'mongodb']))
    records = []
    for engine in ('mysql', 'mongodb'):
        trials = []
        for block in orders:
            for position, config in enumerate(block['order'], 1):
                raw = folder / 'e5b' / engine / f"block_{block['block']:02d}" / config
                info = dict(block=block['block'], order=position, configuration=config, dbms=engine)
                bench.save(raw / 'started.json', info)
                try:
                    e.fresh(engine, 'products_write_e5b')
                    empty = (e.q('SELECT COUNT(*) AS n FROM products_write_e5b')[0]['n']
                             if engine == 'mysql' else e.mongo.products_write_e5b.count_documents({}))
                    assert empty == 0
                    fields = CONFIGS[config]
                    keys = fields if engine == 'mysql' else [[(f, 1)] for f in fields]
                    e.configure(engine, keys, 'products_write_e5b')
                    indexes = e.indexes(engine, 'products_write_e5b')
                    bench.save(raw / 'indexes_before_insert.json', indexes)
                    ms = e.load(engine, 'products_write_e5b', 50000)
                    if engine == 'mysql':
                        counts = e.q('SELECT COUNT(*) AS n, MIN(id) AS lo, MAX(id) AS hi FROM products_write_e5b')[0]
                        e.q('ANALYZE TABLE products_write_e5b')
                        storage = e.q("SELECT DATA_LENGTH, INDEX_LENGTH, DATA_FREE FROM information_schema.TABLES WHERE TABLE_SCHEMA='benchmark_db' AND TABLE_NAME='products_write_e5b'")
                    else:
                        col = e.mongo.products_write_e5b
                        counts = dict(n=col.count_documents({}), lo=col.find_one(sort=[('_id',1)])['_id'], hi=col.find_one(sort=[('_id',-1)])['_id'])
                        storage = e.mongo.command('collStats', 'products_write_e5b')
                    assert counts == dict(n=50000, lo=1, hi=50000)
                    trial = dict(**info, wall_ms=ms, counts=counts, empty_count=empty,
                                 batch_size=bench.BATCH, indexes=indexes, storage=storage, failures=[])
                    bench.save(raw / 'trial.json', trial)
                    trials.append(trial)
                    print(f"E5b {engine} block {block['block']} {config}: {ms:.1f} ms", flush=True)
                except Exception as ex:
                    bench.save(raw / 'failure.json', dict(**info, error=str(ex), traceback=traceback.format_exc()))
                    raise
        baseline = statistics.median(t['wall_ms'] for t in trials if t['configuration'] == 'baseline')
        for config in CONFIGS:
            selected = [t for t in trials if t['configuration'] == config]
            r = dict(experiment='E5b', dbms=engine, configuration=config, trials=selected,
                     **describe([t['wall_ms'] for t in selected]))
            r['write_overhead'] = r['median_ms'] / baseline
            records.append(r)
    return records


def stages(value):
    if isinstance(value, dict):
        return ({value['stage']} if 'stage' in value else set()).union(*(stages(v) for v in value.values()))
    if isinstance(value, list):
        return set().union(*(stages(v) for v in value))
    return set()


def read_comparison(e, folder):
    records = []
    for engine in ('mysql', 'mongodb'):
        before = e.indexes(engine)
        bench.save(folder / 'e6b' / engine / 'indexes_before.json', before)
        # Validate restoration support before changing any index.
        if engine == 'mysql':
            assert all(i['Key_name'] == 'PRIMARY' or
                       (i['Key_name'].startswith('bench_') and i['Column_name'] and not i.get('Sub_part')) for i in before)
        else:
            assert all(i['name'] == '_id_' or i['name'].startswith('bench_') for i in before)
        try:
            e.configure(engine, [])
            if engine == 'mysql':
                e.q('CREATE INDEX bench_e6b_status ON products(status)')
                e.q('ANALYZE TABLE products')
            else:
                e.mongo.products.create_index([('status',1)], name='bench_e6b_status')
            for status, expected in STATUSES.items():
                for mode in ('natural', 'forced_scan'):
                    raw = folder / 'e6b' / engine / status / mode
                    bench.save(raw / 'indexes.json', e.indexes(engine))
                    sql = 'SELECT * FROM products' + (' IGNORE INDEX (bench_e6b_status)' if mode == 'forced_scan' else '') + ' WHERE status = %s'
                    cmd = dict(find='products', filter={'status': status})
                    if mode == 'forced_scan':
                        cmd['hint'] = {'$natural': 1}
                    if engine == 'mysql':
                        plan = e.q('EXPLAIN ' + sql, (status,))
                        analyzed = e.q('EXPLAIN ANALYZE ' + sql, (status,))
                        bench.save(raw / 'explain.json', plan)
                        bench.save(raw / 'explain_format_json.json', e.q('EXPLAIN FORMAT=JSON ' + sql, (status,)))
                        bench.save(raw / 'explain_analyze.json', analyzed)
                        if mode == 'forced_scan':
                            assert plan[0]['type'] == 'ALL' and 'Table scan on products' in str(analyzed)
                        metrics = dict(access_type=plan[0]['type'], chosen_index=plan[0]['key'],
                                       estimated_rows=plan[0]['rows'], actual_iterator_output=analyzed)
                    else:
                        plan = e.mongo.command('explain', cmd, verbosity='executionStats')
                        bench.save(raw / 'explain_executionStats.json', plan)
                        s = sorted(stages(plan['queryPlanner']['winningPlan']))
                        if mode == 'forced_scan':
                            assert 'COLLSCAN' in s and 'IXSCAN' not in s
                        stats = plan['executionStats']
                        assert stats['nReturned'] == expected
                        metrics = dict(stages=s, keys_examined=stats['totalKeysExamined'],
                                       docs_examined=stats['totalDocsExamined'], server_ms=stats['executionTimeMillis'])
                    bench.save(raw / 'query.json', dict(sql=sql, params=[status]) if engine == 'mysql' else cmd)
                    def execute():
                        if engine == 'mysql':
                            return len(e.q(sql, (status,)))
                        cursor = e.mongo.products.find({'status': status})
                        if mode == 'forced_scan':
                            cursor = cursor.hint([('$natural', 1)])
                        return sum(1 for _ in cursor)
                    for i in range(3):
                        n = execute()
                        assert n == expected
                        bench.save(raw / f'warmup_{i+1}.json', dict(result_count=n))
                    values = []
                    for i in range(7):
                        start = time.perf_counter_ns()
                        n = execute()
                        ms = (time.perf_counter_ns()-start)/1e6
                        assert n == expected
                        values.append(ms)
                        bench.save(raw / f'measured_{i+1}.json', dict(wall_ms=ms, result_count=n))
                    r = dict(experiment='E6b', dbms=engine, configuration=f'{status}/{mode}',
                             status_value=status, mode=mode, result_count=expected,
                             warmup_runs=3, measured_runs=7, metrics=metrics, **describe(values))
                    bench.save(raw / 'summary.json', r)
                    records.append(r)
                    print(f'E6b {engine} {status} {mode}: {r["median_ms"]:.1f} ms', flush=True)
        finally:
            e.configure(engine, [])
            if engine == 'mysql':
                for name in sorted({i['Key_name'] for i in before} - {'PRIMARY'}):
                    parts = sorted([i for i in before if i['Key_name'] == name], key=lambda i:i['Seq_in_index'])
                    fields = ', '.join('`'+i['Column_name']+'`'+(' DESC' if i['Collation']=='D' else '') for i in parts)
                    unique = 'UNIQUE ' if parts[0]['Non_unique'] == 0 else ''
                    e.q(f'CREATE {unique}INDEX `{name}` ON products ({fields})')
                e.q('ANALYZE TABLE products')
            else:
                for idx in before:
                    if idx['name'] != '_id_':
                        options = {k:v for k,v in idx.items() if k not in ('v','key','ns')}
                        e.mongo.products.create_index(list(idx['key'].items()), **options)
            bench.save(folder / 'e6b' / engine / 'indexes_restored.json', e.indexes(engine))
    return records


def check_environment(env):
    baseline = json.loads(BASELINE.read_text(encoding='utf-8'))
    assert env['mysql_version'] == baseline['mysql_version'], 'MySQL version differs from baseline'
    assert env['mongodb_build']['version'] == baseline['mongodb_version'], 'MongoDB version differs from baseline'
    assert env['image_locks'] == baseline['image_locks'], 'Container image differs from baseline'
    for name in ('innodb_flush_log_at_trx_commit', 'sync_binlog', 'innodb_buffer_pool_size', 'innodb_page_size'):
        original = next(v['Value'] for v in baseline['mysql_config'] if v['Variable_name'] == name)
        current = next(v['Value'] for v in env['mysql_config'] if v['Variable_name'] == name)
        assert original == current, ('Changed MySQL setting', name)
    assert env['mongodb_config']['parsed'] == baseline['mongodb_config']['parsed'], 'MongoDB configuration differs from baseline'


def check_read_indexes(e, prepare):
    for engine in ('mysql', 'mongodb'):
        exists = (e.q("SHOW TABLES LIKE 'products'") if engine == 'mysql'
                  else e.mongo.list_collection_names(filter={'name': 'products'}))
        if not exists:
            if not prepare:
                raise RuntimeError('Missing products. Use --prepare to load the canonical dataset.')
            continue
        for entry in e.indexes(engine):
            name = entry['Key_name'] if engine == 'mysql' else entry['name']
            if name == ('PRIMARY' if engine == 'mysql' else '_id_'):
                continue
            if not name.startswith('bench_'):
                raise RuntimeError(f'{engine}: unowned products index {name}; refusing to modify products.')
            if not prepare and engine == 'mysql' and (not entry['Column_name'] or entry.get('Sub_part')):
                raise RuntimeError(f'MySQL index {name} cannot be restored by E6b. Use --prepare to rebuild canonical products.')


def run(blocks=10, *, prepare=False):
    if blocks < 10:
        raise ValueError('E5b requires at least 10 blocks')
    preserved = snapshot()
    folder = bench.new_run()
    print('Supplementary evidence:', folder, flush=True)
    bench.save(folder / 'preserved_results_sha256.json', preserved)
    e = None
    try:
        bench.save(folder / 'dataset_verification.json', bench.verify())
        if prepare:
            bench.up()
        e = SupplementEngines()
        env = bench.environment(e)
        bench.save(folder / 'environment.json', env)
        check_environment(env)
        check_read_indexes(e, prepare)
        if prepare:
            bench.save(folder / 'reset_verification.json', e.reset())
        bench.save(folder / 'full_data_digest_before.json', verify_all())
        records = write_blocks(e, folder, blocks)
        bench.save(folder / 'summary.json', records)
        records += read_comparison(e, folder)
        bench.save(folder / 'summary.json', records)
        fields = ['experiment','dbms','configuration','median_ms','q1_ms','q3_ms','iqr_ms','min_ms','max_ms','write_overhead']
        with (folder / 'summary.csv').open('w', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore'); w.writeheader(); w.writerows(records)
        bench.save(folder / 'full_data_digest_after.json', verify_all())
        assert all(hashlib.sha256((bench.ROOT / name).read_bytes()).hexdigest() == h for name,h in preserved.items())
        bench.save(folder / 'preservation_check.json', dict(status='PASS', files=len(preserved)))
        bench.save(folder / 'run_status.json', dict(status='PASS', blocks=blocks, seed=SEED))
    except Exception as ex:
        bench.save(folder / 'run_status.json', dict(status='FAILED', error=str(ex), traceback=traceback.format_exc()))
        raise
    finally:
        if e: e.close()
    return folder


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--blocks', type=int, default=10)
    p.add_argument('--prepare', action='store_true', help='Start the services and reload canonical products before running E5b/E6b.')
    a = p.parse_args()
    run(a.blocks, prepare=a.prepare)


if __name__ == '__main__':
    main()
