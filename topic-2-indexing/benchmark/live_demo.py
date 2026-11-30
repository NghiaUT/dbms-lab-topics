"""Run real execution plans for a short presentation, without benchmark repetitions."""
import argparse
import json
import re
import sys
from decimal import Decimal

from bench import Engines, up
from read_specs import EXPECTED_ROWS, MVI_EXPRESSION, MVI_SESSION_SQL, READ_SPECS, index_keys


PRESETS = {'core': (1, 3, 4, 7), 'tight': (1, 4, 7)}
ENGINES = ('mysql', 'mongodb')
TITLES = {1: 'Tìm một SKU', 2: 'Index đơn và index ghép', 3: 'Thứ tự cột trong index ghép',
          4: 'Covering index', 7: 'Index trên phần tử của mảng'}
ACTUAL = re.compile(r'\(actual time=[^ ]+ rows=(\d+(?:\.\d+)?(?:e[+-]?\d+)?) loops=(\d+)\)', re.I)
ROOT_TIME = re.compile(r'\(actual time=[^ ]+\.\.(\d+(?:\.\d+)?(?:e[+-]?\d+)?) rows=[^ ]+ loops=1\)', re.I)
CASE_LABELS = {
    'scan': 'Quét toàn bộ', 'sku': 'Index SKU', 'category': 'Index category',
    'category_price': 'Index category + price', 'sort_first': 'Ưu tiên thứ tự ngày',
    'range_first': 'Ưu tiên khoảng giá', 'noncovering': 'Index thiếu name',
    'covering': 'Index có name', 'array_index': 'Index phần tử tags',
}
PATH_LABELS = {'ALL': 'quét bảng', 'ref': 'tra cứu theo giá trị', 'range': 'quét một khoảng index',
               'COLLSCAN': 'quét collection', 'IXSCAN': 'đọc index'}


def iterator_rows(line):
    """Rows emitted by a single execution of an iterator, not rows examined."""
    match = ACTUAL.search(line)
    if match and int(match[2]) == 1:
        rows = Decimal(match[1])
        if rows == rows.to_integral_value():
            return int(rows)
    return None


def mysql_observation(explain, analyzed):
    plan = explain[0]
    flags = {token.strip() for token in (plan.get('Extra') or '').split(';')}
    tree = (analyzed[0].get('EXPLAIN') or '').splitlines()
    nodes = [line for line in tree if line.lstrip().startswith('-> ')]
    sort_inputs = [nodes[i + 1] for i, line in enumerate(nodes[:-1])
                   if line.lstrip().startswith('-> Sort:') and len(nodes[i + 1]) - len(nodes[i + 1].lstrip()) > len(line) - len(line.lstrip())]
    scan_nodes = [line for line in nodes if line.lstrip().startswith('-> Table scan on products')]
    lookups = [line for line in nodes if 'using ' + str(plan.get('key')) in line]
    access_node = lookups[0] if lookups else None
    root_time = ROOT_TIME.search(nodes[0]) if nodes else None
    return dict(path=plan.get('type'), key=plan.get('key'), returned=iterator_rows(nodes[0]) if nodes else None,
                sort='Using filesort' in flags or any(line.lstrip().startswith('-> Sort:') for line in nodes),
                sort_input=iterator_rows(sort_inputs[0]) if len(sort_inputs) == 1 else None,
                scan_output=iterator_rows(scan_nodes[0]) if len(scan_nodes) == 1 else None,
                covering='Using index' in flags,
                iterator=access_node.split('  (cost=', 1)[0].strip().removeprefix('-> ') if access_node else None,
                index_output=iterator_rows(access_node) if access_node else None,
                plan_ms=Decimal(root_time[1]) if root_time else None)


def winning_nodes(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from winning_nodes(child)
    elif isinstance(value, list):
        for child in value:
            yield from winning_nodes(child)


def mongo_observation(explain):
    stats = explain['executionStats']
    if stats.get('executionSuccess') is False:
        raise RuntimeError('MongoDB explain execution failed')
    winner = explain['queryPlanner']['winningPlan']
    nodes = list(winning_nodes(winner.get('queryPlan', winner)))
    stages = {node.get('stage') for node in nodes}
    access = sorted(stages & {'COLLSCAN', 'IXSCAN', 'EXPRESS_IXSCAN', 'DISTINCT_SCAN', 'IDHACK'})
    names = sorted({node['indexName'] for node in nodes if node.get('indexName')})
    multikey = [node['isMultiKey'] for node in nodes if isinstance(node.get('isMultiKey'), bool)]
    fetch = 'FETCH' in stages
    fetch_after_sort = any(node.get('stage') == 'FETCH' and
                           any(child.get('stage') == 'SORT' for child in winning_nodes(node))
                           for node in nodes)
    docs = stats.get('totalDocsExamined')
    return dict(path='+'.join(access) or None, key=','.join(names) or None, returned=stats.get('nReturned'),
                keys=stats.get('totalKeysExamined'), docs=docs, fetch=fetch, sort='SORT' in stages,
                covering='PROJECTION_COVERED' in stages and not fetch and docs == 0,
                multikey=any(multikey) if multikey else None, plan_ms=stats.get('executionTimeMillis'),
                fetch_after_sort=fetch_after_sort)


def mongo_query(find):
    filt, projection, sort, limit = find
    cmd = dict(find='products', filter=filt)
    if projection is not None:
        cmd['projection'] = projection
    if sort:
        cmd['sort'] = dict(sort)
    if limit:
        cmd['limit'] = limit
    return cmd


def shown(value):
    if isinstance(value, bool):
        return 'yes' if value else 'no'
    if isinstance(value, int):
        return f'{value:,}'
    if isinstance(value, Decimal):
        return format(value, 'f')
    return 'n/a' if value is None else str(value)


def compact(number, engine, obs):
    access = PATH_LABELS.get(obs['path'], 'đường truy cập')
    used = f"dùng index {obs['key']}" if obs['key'] else 'không dùng index'
    parts = [f"{access} ({shown(obs['path'])})", used]
    if engine == 'mongodb':
        parts += [f"{shown(obs['keys'])} key, {shown(obs['docs'])} document đã đọc"]
    elif number in (1, 7) and obs['path'] == 'ALL':
        parts.append(f"scan đưa {shown(obs['scan_output'])} dòng vào bước lọc")
    elif number == 7 and obs['index_output'] is not None:
        parts.append(f"lookup trả {shown(obs['index_output'])} dòng ứng viên")
    parts.append(f"trả {shown(obs['returned'])}")
    lines = ['  ' + ' | '.join(parts)]
    if number == 3:
        detail = 'có bước SORT riêng' if obs['sort'] else 'không có bước SORT riêng'
        if engine == 'mysql' and obs['sort']:
            detail += f" ({shown(obs['sort_input'])} dòng vào sort)"
        lines.append('  ' + detail)
    if number == 4:
        if engine == 'mongodb':
            detail = ('PROJECTION_COVERED, không FETCH: trả kết quả từ index' if obs['covering']
                      else 'FETCH: đọc document để lấy cột/projection còn thiếu' if obs['fetch']
                      else 'Chưa có đủ bằng chứng covering')
        elif obs['covering']:
            detail = 'Using index: name và price lấy trực tiếp từ index'
        elif obs['key']:
            detail = 'Index tìm Books, sau đó đọc bản ghi InnoDB để trả đủ projection'
        else:
            detail = 'Plan không dùng index để trả projection'
        lines.append('  ' + detail)
        if engine == 'mysql' and obs['iterator']:
            lines.append('  Plan: ' + obs['iterator'])
    if number == 7 and engine == 'mongodb':
        if obs['multikey'] is not None:
            lines.append(f"  isMultiKey={str(obs['multikey']).lower()} (index trên từng phần tử của tags)")
        if obs['fetch']:
            lines.append('  FETCH: lấy document đầy đủ sau khi tìm tag')
    if number == 7 and engine == 'mysql' and obs['iterator']:
        lines.append('  Plan: ' + obs['iterator'])
    return '\n'.join(lines)


def show_dataset(e, counts):
    columns = e.q('SHOW COLUMNS FROM products')
    projection = {'_id': 1, 'sku': 1, 'name': 1, 'category': 1, 'price': 1, 'status': 1,
                  'created_at': 1, 'rating': 1, 'tags': 1, 'description': 1}
    ids = (115, 134, 54321)  # Electronics/gaming, Books, and the exact E1 SKU.
    rows = e.q('SELECT * FROM products WHERE id IN (%s, %s, %s) ORDER BY id', ids)
    docs = list(e.mongo.products.find({'_id': {'$in': list(ids)}}, projection).sort('_id', 1))
    if [row['id'] for row in rows] != list(ids) or [doc['_id'] for doc in docs] != list(ids):
        raise RuntimeError('Thiếu bản ghi mẫu trong dataset. Kiểm tra lại bằng prepare.')
    print('DATASET | benchmark_db.products (đọc trực tiếp)')
    print(f'MySQL: {counts[0]:,} dòng | MongoDB: {counts[1]:,} document cùng bộ dữ liệu')
    print('MySQL: ' + ', '.join(f"{c['Field']} ({c['Type']})" for c in columns))
    print('MongoDB: _id số nguyên, created_at kiểu BSON Date, tags là mảng chuỗi.')
    print('id/_id định danh sản phẩm. sku dùng để tìm chính xác, category/price/created_at để lọc và sắp xếp.')
    print('Mẫu MySQL (chọn vài trường):')
    for row in rows:
        print(f"  {row['id']} | {row['sku']} | {row['category']} | price={row['price']} | tags={row['tags']}")
    print('Một document MongoDB tương ứng (description rút gọn):')
    sample = dict(docs[0])
    sample['description'] = sample['description'][:60] + '…'
    print(json.dumps(sample, indent=2, ensure_ascii=False, default=str))


def assert_owned(e, engine):
    field, primary = ('Key_name', 'PRIMARY') if engine == 'mysql' else ('name', '_id_')
    foreign = {index[field] for index in e.indexes(engine)
               if index[field] != primary and not index[field].startswith('bench_')}
    if foreign:
        raise RuntimeError(f'{engine}: refusing to change non-benchmark indexes: {sorted(foreign)}')


def format_index_state(engine, indexes):
    """Format observed secondary/benchmark indexes, excluding PRIMARY and _id_."""
    if engine == 'mysql':
        grouped = {}
        for pos, row in enumerate(indexes):
            name = row.get('Key_name')
            if not name or name == 'PRIMARY':
                continue
            grouped.setdefault(name, []).append((int(row.get('Seq_in_index') or 0), pos, row))
        if not grouped:
            return 'none'
        rendered = []
        for name in sorted(grouped):
            parts = []
            for _, _, row in sorted(grouped[name], key=lambda item: (item[0], item[1])):
                expr = row.get('Column_name') or row.get('Expression')
                if not expr:
                    continue
                part = str(expr).strip()
                if row.get('Collation') == 'D':
                    part += ' DESC'
                parts.append(part)
            rendered.append(f"{name}({', '.join(parts)})" if parts else name)
        return '; '.join(rendered)

    rendered = []
    for idx in sorted((i for i in indexes if i.get('name') and i.get('name') != '_id_'), key=lambda i: i['name']):
        key = idx.get('key') or {}
        items = key.items() if hasattr(key, 'items') else key
        parts = []
        for field, direction in items:
            if direction == -1:
                parts.append(f'{field} DESC')
            elif direction == 1:
                parts.append(str(field))
            else:
                parts.append(f'{field} {direction}')
        name = idx['name']
        rendered.append(f"{name}({', '.join(parts)})" if parts else name)
    return '; '.join(rendered) if rendered else 'none'


def index_state(e, engine):
    """Read and format the actual secondary-index state currently active in the DB."""
    return format_index_state(engine, e.indexes(engine))


def show_plan(number, engine, obs, plans, raw):
    print(compact(number, engine, obs), flush=True)
    if raw:
        if engine == 'mysql':
            print('EXPLAIN\n' + json.dumps(plans['explain'], indent=2, default=str))
            print('EXPLAIN ANALYZE\n' + plans['explain_analyze'][0]['EXPLAIN'])
        else:
            print('explain(executionStats)\n' + json.dumps(plans, indent=2, default=str))
    if obs['returned'] != EXPECTED_ROWS[number]:
        raise RuntimeError(f'E{number} {engine}: expected {EXPECTED_ROWS[number]:,} returned rows, got {shown(obs["returned"])}')


def present(e, number, engines, *, raw=False, step=False):
    sql, find, cases = READ_SPECS[number]
    print(f'\nE{number} | {TITLES[number]}', flush=True)
    for engine in engines:
        print(f'\n{"MySQL" if engine == "mysql" else "MongoDB"}', flush=True)
        print('  ' + (sql if engine == 'mysql' else json.dumps(mongo_query(find), ensure_ascii=False)), flush=True)
        results = []
        if number == 7 and engine == 'mysql':
            e.q(MVI_SESSION_SQL)
        for offset, (name, fields) in enumerate(cases):
            if offset and step:
                input('Enter for the second index configuration... ')
            keys = index_keys(number, engine, fields)
            order = ', '.join(field + (' DESC' if direction == -1 else '') for field, direction in fields)
            if number == 7 and engine == 'mysql' and keys:
                order = 'MVI: ' + MVI_EXPRESSION
            label = CASE_LABELS[name]
            print(f'{"A" if offset == 0 else "B"}. {label} [{order or "không có index phụ"}]', flush=True)
            e.configure(engine, keys)
            print(f'  DB index state: {index_state(e, engine)}', flush=True)
            if engine == 'mysql':
                explain = e.q('EXPLAIN ' + sql)
                analyzed = e.q('EXPLAIN ANALYZE ' + sql)
                obs = mysql_observation(explain, analyzed)
                plans = dict(explain=explain, explain_analyze=analyzed) if raw else None
            else:
                cmd = mongo_query(find)
                plans = e.mongo.command('explain', cmd, verbosity='executionStats')
                obs = mongo_observation(plans)
            show_plan(number, engine, obs, plans, raw)
            results.append(obs)
        a, b = results
        timer = 'EXPLAIN ANALYZE' if engine == 'mysql' else 'executionStats.executionTimeMillis'
        print(f"  Thời gian thực thi DBMS (1 lượt, {timer}): A {shown(a['plan_ms'])} ms → B {shown(b['plan_ms'])} ms", flush=True)
        if number == 3 and not a['sort'] and b['sort']:
            if engine == 'mongodb':
                print(f"  A đọc theo ngày và kiểm tra giá trên index, dừng khi đủ 50 ({shown(a['keys'])} key).")
                print(f"  B đọc cả khoảng giá ({shown(b['keys'])} key), rồi chọn 50 mới nhất vì key ưu tiên giá.")
                if b['fetch_after_sort']:
                    print(f"  B chỉ FETCH sau khi sort và chọn top 50, nên đọc {shown(b['docs'])} document.")
            else:
                print('  A đã đi theo ngày mới nhất. B lọc theo giá trước rồi sort vì ngày chỉ có thứ tự bên trong từng giá.')


def sanity(e):
    e.guard('products')
    mysql = e.q('SELECT COUNT(*) AS n FROM products')[0]['n']
    mongo = e.mongo.products.count_documents({}, hint='_id_')
    if (mysql, mongo) != (100000, 100000):
        raise RuntimeError(f'Expected 100,000 products on both engines; MySQL={mysql:,}, MongoDB={mongo:,}')
    return mysql, mongo


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['doctor', 'prepare', 'dataset', *PRESETS, *map(str, READ_SPECS)])
    parser.add_argument('--engine', choices=['both', *ENGINES], default='both')
    parser.add_argument('--raw', action='store_true')
    parser.add_argument('--step', action='store_true')
    args = parser.parse_args(argv)
    if args.step and not sys.stdin.isatty():
        parser.error('--step requires an interactive terminal')
    e = None
    try:
        if args.action == 'prepare':
            print('Preparing benchmark_db.products: reloading canonical data on both engines.', flush=True)
            up()
        e = Engines()
        if args.action == 'prepare':
            if e.q("SHOW TABLES LIKE 'products'"):
                assert_owned(e, 'mysql')
            if e.mongo.list_collection_names(filter={'name': 'products'}):
                assert_owned(e, 'mongodb')
            e.reset()
        counts = sanity(e)
        if args.action in ('doctor', 'prepare'):
            version = e.q('SELECT VERSION() AS version')[0]['version']
            print(f'MySQL {version}: {counts[0]:,} products')
            print(f'MongoDB {e.client.server_info()["version"]}: {counts[1]:,} products')
        elif args.action == 'dataset':
            show_dataset(e, counts)
        else:
            engines = ENGINES if args.engine == 'both' else (args.engine,)
            for engine in engines:
                assert_owned(e, engine)
            print(f'LIVE | benchmark_db | {counts[0]:,} products per database', flush=True)
            numbers = PRESETS[args.action] if args.action in PRESETS else (int(args.action),)
            for number in numbers:
                present(e, number, engines, raw=args.raw, step=args.step)
    except (Exception, KeyboardInterrupt) as ex:
        print(f'Live demo stopped: {str(ex) or "interrupted"}', file=sys.stderr)
        print('Start Docker Desktop, then run doctor. Use prepare only to reload missing/invalid benchmark data.', file=sys.stderr)
        return 1
    finally:
        if e is not None:
            e.close()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
