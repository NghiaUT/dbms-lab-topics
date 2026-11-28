OBSERVED: Results below come from saved raw evidence. Times are client wall milliseconds.

| Experiment | Engine | Configuration | Median ms | Count | Plan |
|---|---|---|---:|---:|---|
| E3 | mongodb | range_first | 19.7823 | 50 | {"stages": ["FETCH", "IXSCAN", "SORT"], "index_names": ["bench_0"], "nReturned": 50, "executionTimeMillis": 12} |
| E3 | mongodb | sort_first | 3.1535 | 50 | {"stages": ["FETCH", "IXSCAN", "LIMIT"], "index_names": ["bench_0"], "nReturned": 50, "executionTimeMillis": 2} |
| E3 | mysql | range_first | 22.4194 | 50 | {"chosen_index": "bench_0", "access_type": "range", "estimated_rows": 15178, "extra": "Using index condition; Using filesort", "actual_iterator_output": [{"EXPLAIN": "-> Limit: 50 row(s)  (cost=6830 rows=50) (actual time=28.9..28.9 rows=50 loops=1)\n    -> Sort: products.created_at DESC, limit input to 50 row(s) per chunk  (cost=6830 rows=15178) (actual time=28.9..28.9 rows=50 loops=1)\n        -> Index range scan on products using bench_0 over (category = 'Electronics' AND 100.00 <= price <= 900.00), with index condition: ((products.category = 'Electronics') and (products.price between 100.00 and 900.00))  (cost=6830 rows=15178) (actual time=0.0644..24 rows=7997 loops=1)\n"}]} |
| E3 | mysql | sort_first | 3.1923 | 50 | {"chosen_index": "bench_0", "access_type": "ref", "estimated_rows": 19310, "extra": "Using index condition", "actual_iterator_output": [{"EXPLAIN": "-> Limit: 50 row(s)  (cost=1730 rows=50) (actual time=0.0343..0.201 rows=50 loops=1)\n    -> Index lookup on products using bench_0 (category='Electronics'), with index condition: (products.price between 100.00 and 900.00)  (cost=1730 rows=19310) (actual time=0.0334..0.196 rows=50 loops=1)\n"}]} |

INFERRED: Interpret mechanisms from the observed access paths before timings.

E3 mysql: range_first used access range, key bench_0, Extra=Using index condition; Using filesort; sort_first used access ref, key bench_0, Extra=Using index condition. Actual iterator rows, loops and time are retained in each raw EXPLAIN ANALYZE.

E3 mongodb: range_first used FETCH,IXSCAN,SORT, examined 7997 keys / 50 documents; sort_first used FETCH,IXSCAN,LIMIT, examined 57 keys / 50 documents.

NOT ESTABLISHED: Overall DBMS superiority, physical I/O counts, a universal selectivity threshold, cold-cache behavior, production reliability, or statistical reproducibility. MySQL iterator rows and MongoDB documents/keys are distinct metrics.
