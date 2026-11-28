"""Validate canonical inputs without modifying or regenerating them."""
import csv
import hashlib
import json
import statistics
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if not __debug__:
    raise RuntimeError('Run without -O: input assertions must stay enabled.')


def verify():
    checksums = {}
    manifest = ROOT / 'SHA256SUMS.txt'
    if manifest.exists():
        for line in manifest.read_text().splitlines():
            expected, name = line.split(maxsplit=1)
            path = (ROOT / name.strip()).resolve()
            assert path.parent == ROOT, 'Manifest path escapes workspace'
            actual = hashlib.sha256(path.read_bytes()).hexdigest()
            checksums[name] = actual
            assert actual == expected, f'Checksum contradiction: {name}'
    cats, statuses, tags = Counter(), Counter(), Counter()
    prices, dates, skus = [], [], set()
    e2 = e3 = count = 0
    with (ROOT / 'products.csv').open(newline='', encoding='utf-8') as cf, (ROOT / 'products.ndjson').open(encoding='utf-8') as nf:
        for count, row in enumerate(csv.DictReader(cf), 1):
            doc = json.loads(next(nf))
            assert int(row['id']) == doc['_id'] == count
            for field in ('sku', 'name', 'category', 'status', 'description'):
                assert row[field] == doc[field], (count, field)
            for field in ('price', 'rating'):
                assert float(row[field]) == doc[field], (count, field)
            assert json.loads(row['tags']) == doc['tags']
            assert row['created_at'].replace(' ', 'T') + 'Z' == doc['created_at']['$date']
            assert 1 <= len(doc['tags']) <= 4
            skus.add(row['sku'])
            cats[row['category']] += 1
            statuses[row['status']] += 1
            tags.update(doc['tags'])
            prices.append(doc['price'])
            dates.append(row['created_at'])
            e2 += row['category'] == 'Electronics' and 100 <= doc['price'] <= 200
            e3 += row['category'] == 'Electronics' and 100 <= doc['price'] <= 900
        assert not nf.readline(), 'Extra NDJSON records'
    summary = json.loads((ROOT / 'distribution_summary.json').read_text())
    observed = dict(rows=count, category_counts=dict(cats), status_counts=dict(statuses), price_min=min(prices), price_max=max(prices), price_median=statistics.median(prices), electronics_price_100_200=e2, electronics_price_100_900=e3, tag_counts=dict(tags))
    for key, value in observed.items():
        assert summary[key] == value, f'Distribution contradiction: {key}'
    assert count == len(skus) == 100000
    assert len(cats) == 10 and set(cats.values()) == {10000}
    assert statuses == Counter(ACTIVE=80000, INACTIVE=15000, DISCONTINUED=4000, DRAFT=1000)
    assert min(dates) >= '2024-01-01' and max(dates) < '2026-01-01'
    return dict(status='PASS', checksums=checksums, **observed, created_at_min=min(dates), created_at_max=max(dates), logical_pairs_verified=count)


if __name__ == '__main__':
    print(json.dumps(verify(), indent=2))
