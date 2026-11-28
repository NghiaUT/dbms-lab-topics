OBSERVED: Results below come from saved raw evidence. Times are client wall milliseconds.

| Experiment | Engine | Configuration | Median ms | Count | Plan |
|---|---|---|---:|---:|---|
| E4 | mongodb | covering | 39.734 | 10000 | {"stages": ["IXSCAN", "PROJECTION_COVERED"], "index_names": ["bench_0"], "nReturned": 10000, "executionTimeMillis": 6} |
| E4 | mongodb | noncovering | 34.0573 | 10000 | {"stages": ["FETCH", "IXSCAN", "PROJECTION_SIMPLE"], "index_names": ["bench_0"], "nReturned": 10000, "executionTimeMillis": 20} |
| E4 | mysql | covering | 139.8018 | 10000 | {"chosen_index": "bench_0", "access_type": "ref", "estimated_rows": 19434, "extra": "Using index", "actual_iterator_output": [{"EXPLAIN": "-> Covering index lookup on products using bench_0 (category='Books')  (cost=3329 rows=19434) (actual time=0.0593..2.82 rows=10000 loops=1)\n"}]} |
| E4 | mysql | noncovering | 165.9181 | 10000 | {"chosen_index": "bench_0", "access_type": "ref", "estimated_rows": 18294, "extra": null, "actual_iterator_output": [{"EXPLAIN": "-> Index lookup on products using bench_0 (category='Books')  (cost=3344 rows=18294) (actual time=0.691..25.5 rows=10000 loops=1)\n"}]} |

INFERRED: Interpret mechanisms from the observed access paths before timings.

E4 mysql: covering used access ref, key bench_0, Extra=Using index; noncovering used access ref, key bench_0, Extra=None. Actual iterator rows, loops and time are retained in each raw EXPLAIN ANALYZE.

E4 mongodb: covering used IXSCAN,PROJECTION_COVERED, examined 10000 keys / 0 documents; noncovering used FETCH,IXSCAN,PROJECTION_SIMPLE, examined 10000 keys / 10000 documents.
Zero examined documents with index access supports coverage even when client timing is slower. Coverage does not guarantee lower wall time in this run.

NOT ESTABLISHED: Overall DBMS superiority, physical I/O counts, a universal selectivity threshold, cold-cache behavior, production reliability, or statistical reproducibility. MySQL iterator rows and MongoDB documents/keys are distinct metrics.
