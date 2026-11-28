"""Shared query and index definitions; no execution or measurement policy."""

READ_SPECS = {
    1: ("SELECT * FROM products WHERE sku = 'SKU-0054321'", ({'sku': 'SKU-0054321'}, None, None, 0), [('scan', []), ('sku', [('sku', 1)])]),
    2: ("SELECT * FROM products WHERE category = 'Electronics' AND price BETWEEN 100.00 AND 200.00", ({'category': 'Electronics', 'price': {'$gte': 100, '$lte': 200}}, None, None, 0), [('category', [('category', 1)]), ('category_price', [('category', 1), ('price', 1)])]),
    3: ("SELECT * FROM products WHERE category = 'Electronics' AND price BETWEEN 100.00 AND 900.00 ORDER BY created_at DESC LIMIT 50", ({'category': 'Electronics', 'price': {'$gte': 100, '$lte': 900}}, None, [('created_at', -1)], 50), [('sort_first', [('category', 1), ('created_at', -1), ('price', 1)]), ('range_first', [('category', 1), ('price', 1), ('created_at', -1)])]),
    4: ("SELECT name, price FROM products WHERE category = 'Books'", ({'category': 'Books'}, {'_id': 0, 'name': 1, 'price': 1}, None, 0), [('noncovering', [('category', 1), ('price', 1)]), ('covering', [('category', 1), ('price', 1), ('name', 1)])]),
    7: ("SELECT * FROM products WHERE 'gaming' MEMBER OF(tags)", ({'tags': 'gaming'}, None, None, 0), [('scan', []), ('array_index', [('tags', 1)])]),
}
EXPECTED_ROWS = {1: 1, 2: 967, 3: 50, 4: 10000, 7: 19981}
MVI_EXPRESSION = 'CAST(tags AS CHAR(32) ARRAY)'
MVI_SESSION_SQL = 'SET NAMES utf8mb4 COLLATE utf8mb4_0900_bin'


def index_keys(number, engine, fields):
    if not fields:
        return []
    if engine == 'mongodb':
        return [fields]
    if number == 7:
        return [f'({MVI_EXPRESSION})']
    return [', '.join(field + (' DESC' if direction == -1 else '') for field, direction in fields)]
