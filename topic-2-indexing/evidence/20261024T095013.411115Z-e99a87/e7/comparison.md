OBSERVED: Results below come from saved raw evidence. Times are client wall milliseconds.

| Experiment | Engine | Configuration | Median ms | Count | Plan |
|---|---|---|---:|---:|---|
| E7 | mongodb | array_index | 231.2512 | 19981 | {"stages": ["FETCH", "IXSCAN"], "index_names": ["bench_0"], "nReturned": 19981, "executionTimeMillis": 22} |
| E7 | mongodb | scan | 249.0917 | 19981 | {"stages": ["COLLSCAN"], "index_names": [], "nReturned": 19981, "executionTimeMillis": 35} |
| E7 | mysql | array_index | 664.3403 | 19981 | {"chosen_index": "bench_0", "access_type": "ref", "estimated_rows": 37144, "extra": "Using where", "actual_iterator_output": [{"EXPLAIN": "-> Filter: json'\"gaming\"' member of (cast(tags as char(32) array))  (cost=5229 rows=37144) (actual time=0.226..73.9 rows=19981 loops=1)\n    -> Index lookup on products using bench_0 (cast(tags as char(32) array)=json'\"gaming\"')  (cost=5229 rows=37144) (actual time=0.219..68.9 rows=19981 loops=1)\n"}]} |
| E7 | mysql | scan | 693.2438 | 19981 | {"chosen_index": null, "access_type": "ALL", "estimated_rows": 98150, "extra": "Using where", "actual_iterator_output": [{"EXPLAIN": "-> Filter: <cache>('gaming') member of (products.tags)  (cost=10320 rows=98150) (actual time=0.0397..50.1 rows=19981 loops=1)\n    -> Table scan on products  (cost=10320 rows=98150) (actual time=0.0255..35.6 rows=100000 loops=1)\n"}]} |

INFERRED: Interpret mechanisms from the observed access paths before timings.

E7 mysql: array_index used access ref, key bench_0, Extra=Using where; scan used access ALL, key None, Extra=Using where. Actual iterator rows, loops and time are retained in each raw EXPLAIN ANALYZE.

E7 mongodb: array_index used FETCH,IXSCAN, examined 19981 keys / 19981 documents; scan used COLLSCAN, examined 0 keys / 100000 documents.

NOT ESTABLISHED: Overall DBMS superiority, physical I/O counts, a universal selectivity threshold, cold-cache behavior, production reliability, or statistical reproducibility. MySQL iterator rows and MongoDB documents/keys are distinct metrics.
