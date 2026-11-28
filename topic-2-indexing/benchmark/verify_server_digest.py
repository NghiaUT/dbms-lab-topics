"""Compare every loaded field in both engines with the canonical CSV."""
import csv
import hashlib
import json
import sys
from pathlib import Path

from bench import Engines, ROOT, save


def digest(rows, engine):
    h = hashlib.sha256()
    count = 0
    for count, row in enumerate(rows, 1):
        identifier = int(row['_id'] if engine == 'mongodb' else row['id'])
        assert identifier == count, (engine, identifier, count)
        normalized = {key: row[key] for key in ('sku','name','category','status','description')}
        normalized.update(id=identifier, price=format(float(row['price']), '.2f'), rating=format(float(row['rating']), '.1f'))
        normalized['tags'] = json.loads(row['tags']) if isinstance(row['tags'], str) else row['tags']
        normalized['created_at'] = str(row['created_at'])
        h.update((json.dumps(normalized, sort_keys=True, ensure_ascii=False, separators=(',', ':')) + '\n').encode())
    assert count == 100000
    return dict(rows=count, sha256=h.hexdigest())


def verify_all():
    import pymysql
    result = {}
    with (ROOT / 'products.csv').open(newline='', encoding='utf-8') as f:
        result['canonical'] = digest(csv.DictReader(f), 'csv')
    e = Engines()
    try:
        with e.sql.cursor(pymysql.cursors.SSDictCursor) as cursor:
            cursor.execute('SELECT * FROM products ORDER BY id')
            result['mysql'] = digest(cursor, 'mysql')
        result['mongodb'] = digest(e.mongo.products.find().sort('_id',1), 'mongodb')
        assert result['canonical'] == result['mysql'] == result['mongodb']
        result['status'] = 'PASS'
    finally:
        e.close()
    return result


if __name__ == '__main__':
    result = verify_all()
    if len(sys.argv) > 1:
        save(Path(sys.argv[1]), result)
    print(json.dumps(result, indent=2))
