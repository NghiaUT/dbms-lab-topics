OBSERVED: Results below come from saved raw evidence. Times are client wall milliseconds.

| Experiment | Engine | Configuration | Median ms | Count | Plan |
|---|---|---|---:|---:|---|
| E6 | mongodb | ACTIVE | 742.079 | 80000 | {"stages": ["FETCH", "IXSCAN"], "index_names": ["bench_0"], "nReturned": 80000, "executionTimeMillis": 55} |
| E6 | mongodb | DISCONTINUED | 44.3771 | 4000 | {"stages": ["FETCH", "IXSCAN"], "index_names": ["bench_0"], "nReturned": 4000, "executionTimeMillis": 8} |
| E6 | mongodb | DRAFT | 17.8378 | 1000 | {"stages": ["FETCH", "IXSCAN"], "index_names": ["bench_0"], "nReturned": 1000, "executionTimeMillis": 2} |
| E6 | mongodb | INACTIVE | 138.749 | 15000 | {"stages": ["FETCH", "IXSCAN"], "index_names": ["bench_0"], "nReturned": 15000, "executionTimeMillis": 12} |
| E6 | mysql | ACTIVE | 2520.0897 | 80000 | {"chosen_index": "bench_0", "access_type": "ref", "estimated_rows": 49075, "extra": null, "actual_iterator_output": [{"EXPLAIN": "-> Index lookup on products using bench_0 (status='ACTIVE')  (cost=6422 rows=49075) (actual time=0.0147..76.2 rows=80000 loops=1)\n"}]} |
| E6 | mysql | DISCONTINUED | 104.403 | 4000 | {"chosen_index": "bench_0", "access_type": "ref", "estimated_rows": 4000, "extra": null, "actual_iterator_output": [{"EXPLAIN": "-> Index lookup on products using bench_0 (status='DISCONTINUED')  (cost=1400 rows=4000) (actual time=0.0305..15.4 rows=4000 loops=1)\n"}]} |
| E6 | mysql | DRAFT | 32.6665 | 1000 | {"chosen_index": "bench_0", "access_type": "ref", "estimated_rows": 1000, "extra": null, "actual_iterator_output": [{"EXPLAIN": "-> Index lookup on products using bench_0 (status='DRAFT')  (cost=350 rows=1000) (actual time=0.0164..2.37 rows=1000 loops=1)\n"}]} |
| E6 | mysql | INACTIVE | 520.8686 | 15000 | {"chosen_index": "bench_0", "access_type": "ref", "estimated_rows": 28328, "extra": null, "actual_iterator_output": [{"EXPLAIN": "-> Index lookup on products using bench_0 (status='INACTIVE')  (cost=4348 rows=28328) (actual time=0.0278..25.8 rows=15000 loops=1)\n"}]} |

INFERRED: Interpret mechanisms from the observed access paths before timings.

E6 mysql: ACTIVE used access ref, key bench_0, Extra=None; DISCONTINUED used access ref, key bench_0, Extra=None; DRAFT used access ref, key bench_0, Extra=None; INACTIVE used access ref, key bench_0, Extra=None. Actual iterator rows, loops and time are retained in each raw EXPLAIN ANALYZE.

E6 mongodb: ACTIVE used FETCH,IXSCAN, examined 80000 keys / 80000 documents; DISCONTINUED used FETCH,IXSCAN, examined 4000 keys / 4000 documents; DRAFT used FETCH,IXSCAN, examined 1000 keys / 1000 documents; INACTIVE used FETCH,IXSCAN, examined 15000 keys / 15000 documents.
These natural planner choices apply to the tested status values and this environment; they establish no universal threshold.

NOT ESTABLISHED: Overall DBMS superiority, physical I/O counts, a universal selectivity threshold, cold-cache behavior, production reliability, or statistical reproducibility. MySQL iterator rows and MongoDB documents/keys are distinct metrics.
