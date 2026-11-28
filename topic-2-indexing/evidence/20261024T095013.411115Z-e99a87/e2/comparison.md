OBSERVED: Results below come from saved raw evidence. Times are client wall milliseconds.

| Experiment | Engine | Configuration | Median ms | Count | Plan |
|---|---|---|---:|---:|---|
| E2 | mongodb | category | 22.6522 | 967 | {"stages": ["FETCH", "IXSCAN"], "index_names": ["bench_0"], "nReturned": 967, "executionTimeMillis": 10} |
| E2 | mongodb | category_price | 17.2717 | 967 | {"stages": ["FETCH", "IXSCAN"], "index_names": ["bench_0"], "nReturned": 967, "executionTimeMillis": 3} |
| E2 | mysql | category | 44.552 | 967 | {"chosen_index": "bench_0", "access_type": "ref", "estimated_rows": 18560, "extra": "Using where", "actual_iterator_output": [{"EXPLAIN": "-> Filter: (products.price between 100.00 and 200.00)  (cost=1721 rows=2062) (actual time=0.21..13.2 rows=967 loops=1)\n    -> Index lookup on products using bench_0 (category='Electronics')  (cost=1721 rows=18560) (actual time=0.0261..12.3 rows=10000 loops=1)\n"}]} |
| E2 | mysql | category_price | 32.9578 | 967 | {"chosen_index": "bench_0", "access_type": "range", "estimated_rows": 967, "extra": "Using index condition", "actual_iterator_output": [{"EXPLAIN": "-> Index range scan on products using bench_0 over (category = 'Electronics' AND 100.00 <= price <= 200.00), with index condition: ((products.category = 'Electronics') and (products.price between 100.00 and 200.00))  (cost=435 rows=967) (actual time=0.133..3.67 rows=967 loops=1)\n"}]} |

INFERRED: Interpret mechanisms from the observed access paths before timings.

E2 mysql: category used access ref, key bench_0, Extra=Using where; category_price used access range, key bench_0, Extra=Using index condition. Actual iterator rows, loops and time are retained in each raw EXPLAIN ANALYZE.

E2 mongodb: category used FETCH,IXSCAN, examined 10000 keys / 10000 documents; category_price used FETCH,IXSCAN, examined 967 keys / 967 documents.

NOT ESTABLISHED: Overall DBMS superiority, physical I/O counts, a universal selectivity threshold, cold-cache behavior, production reliability, or statistical reproducibility. MySQL iterator rows and MongoDB documents/keys are distinct metrics.
