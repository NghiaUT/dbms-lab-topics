OBSERVED: Results below come from saved raw evidence. Times are client wall milliseconds.

| Experiment | Engine | Configuration | Median ms | Count | Plan |
|---|---|---|---:|---:|---|
| E1 | mongodb | scan | 35.0155 | 1 | {"stages": ["COLLSCAN"], "index_names": [], "nReturned": 1, "executionTimeMillis": 55} |
| E1 | mongodb | sku | 2.4831 | 1 | {"stages": ["FETCH", "IXSCAN"], "index_names": ["bench_0"], "nReturned": 1, "executionTimeMillis": 2} |
| E1 | mysql | scan | 41.8316 | 1 | {"chosen_index": null, "access_type": "ALL", "estimated_rows": 98248, "extra": "Using where", "actual_iterator_output": [{"EXPLAIN": "-> Filter: (products.sku = 'SKU-0054321')  (cost=10330 rows=9825) (actual time=34.1..88.7 rows=1 loops=1)\n    -> Table scan on products  (cost=10330 rows=98248) (actual time=0.0228..74 rows=100000 loops=1)\n"}]} |
| E1 | mysql | sku | 2.2137 | 1 | {"chosen_index": "bench_0", "access_type": "ref", "estimated_rows": 1, "extra": null, "actual_iterator_output": [{"EXPLAIN": "-> Index lookup on products using bench_0 (sku='SKU-0054321')  (cost=0.35 rows=1) (actual time=0.0405..0.0457 rows=1 loops=1)\n"}]} |

INFERRED: Interpret mechanisms from the observed access paths before timings.

E1 mysql: scan used access ALL, key None, Extra=Using where; sku used access ref, key bench_0, Extra=None. Actual iterator rows, loops and time are retained in each raw EXPLAIN ANALYZE.

E1 mongodb: scan used COLLSCAN, examined 0 keys / 100000 documents; sku used FETCH,IXSCAN, examined 1 keys / 1 documents.

NOT ESTABLISHED: Overall DBMS superiority, physical I/O counts, a universal selectivity threshold, cold-cache behavior, production reliability, or statistical reproducibility. MySQL iterator rows and MongoDB documents/keys are distinct metrics.
