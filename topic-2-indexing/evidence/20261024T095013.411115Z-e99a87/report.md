OBSERVED: Results below come from saved raw evidence. Times are client wall milliseconds.

| Experiment | Engine | Configuration | Median ms | Count | Plan |
|---|---|---|---:|---:|---|
| E1 | mongodb | scan | 35.0155 | 1 | {"stages": ["COLLSCAN"], "index_names": [], "nReturned": 1, "executionTimeMillis": 55} |
| E1 | mongodb | sku | 2.4831 | 1 | {"stages": ["FETCH", "IXSCAN"], "index_names": ["bench_0"], "nReturned": 1, "executionTimeMillis": 2} |
| E1 | mysql | scan | 41.8316 | 1 | {"chosen_index": null, "access_type": "ALL", "estimated_rows": 98248, "extra": "Using where", "actual_iterator_output": [{"EXPLAIN": "-> Filter: (products.sku = 'SKU-0054321')  (cost=10330 rows=9825) (actual time=34.1..88.7 rows=1 loops=1)\n    -> Table scan on products  (cost=10330 rows=98248) (actual time=0.0228..74 rows=100000 loops=1)\n"}]} |
| E1 | mysql | sku | 2.2137 | 1 | {"chosen_index": "bench_0", "access_type": "ref", "estimated_rows": 1, "extra": null, "actual_iterator_output": [{"EXPLAIN": "-> Index lookup on products using bench_0 (sku='SKU-0054321')  (cost=0.35 rows=1) (actual time=0.0405..0.0457 rows=1 loops=1)\n"}]} |
| E2 | mongodb | category | 22.6522 | 967 | {"stages": ["FETCH", "IXSCAN"], "index_names": ["bench_0"], "nReturned": 967, "executionTimeMillis": 10} |
| E2 | mongodb | category_price | 17.2717 | 967 | {"stages": ["FETCH", "IXSCAN"], "index_names": ["bench_0"], "nReturned": 967, "executionTimeMillis": 3} |
| E2 | mysql | category | 44.552 | 967 | {"chosen_index": "bench_0", "access_type": "ref", "estimated_rows": 18560, "extra": "Using where", "actual_iterator_output": [{"EXPLAIN": "-> Filter: (products.price between 100.00 and 200.00)  (cost=1721 rows=2062) (actual time=0.21..13.2 rows=967 loops=1)\n    -> Index lookup on products using bench_0 (category='Electronics')  (cost=1721 rows=18560) (actual time=0.0261..12.3 rows=10000 loops=1)\n"}]} |
| E2 | mysql | category_price | 32.9578 | 967 | {"chosen_index": "bench_0", "access_type": "range", "estimated_rows": 967, "extra": "Using index condition", "actual_iterator_output": [{"EXPLAIN": "-> Index range scan on products using bench_0 over (category = 'Electronics' AND 100.00 <= price <= 200.00), with index condition: ((products.category = 'Electronics') and (products.price between 100.00 and 200.00))  (cost=435 rows=967) (actual time=0.133..3.67 rows=967 loops=1)\n"}]} |
| E3 | mongodb | range_first | 19.7823 | 50 | {"stages": ["FETCH", "IXSCAN", "SORT"], "index_names": ["bench_0"], "nReturned": 50, "executionTimeMillis": 12} |
| E3 | mongodb | sort_first | 3.1535 | 50 | {"stages": ["FETCH", "IXSCAN", "LIMIT"], "index_names": ["bench_0"], "nReturned": 50, "executionTimeMillis": 2} |
| E3 | mysql | range_first | 22.4194 | 50 | {"chosen_index": "bench_0", "access_type": "range", "estimated_rows": 15178, "extra": "Using index condition; Using filesort", "actual_iterator_output": [{"EXPLAIN": "-> Limit: 50 row(s)  (cost=6830 rows=50) (actual time=28.9..28.9 rows=50 loops=1)\n    -> Sort: products.created_at DESC, limit input to 50 row(s) per chunk  (cost=6830 rows=15178) (actual time=28.9..28.9 rows=50 loops=1)\n        -> Index range scan on products using bench_0 over (category = 'Electronics' AND 100.00 <= price <= 900.00), with index condition: ((products.category = 'Electronics') and (products.price between 100.00 and 900.00))  (cost=6830 rows=15178) (actual time=0.0644..24 rows=7997 loops=1)\n"}]} |
| E3 | mysql | sort_first | 3.1923 | 50 | {"chosen_index": "bench_0", "access_type": "ref", "estimated_rows": 19310, "extra": "Using index condition", "actual_iterator_output": [{"EXPLAIN": "-> Limit: 50 row(s)  (cost=1730 rows=50) (actual time=0.0343..0.201 rows=50 loops=1)\n    -> Index lookup on products using bench_0 (category='Electronics'), with index condition: (products.price between 100.00 and 900.00)  (cost=1730 rows=19310) (actual time=0.0334..0.196 rows=50 loops=1)\n"}]} |
| E4 | mongodb | covering | 39.734 | 10000 | {"stages": ["IXSCAN", "PROJECTION_COVERED"], "index_names": ["bench_0"], "nReturned": 10000, "executionTimeMillis": 6} |
| E4 | mongodb | noncovering | 34.0573 | 10000 | {"stages": ["FETCH", "IXSCAN", "PROJECTION_SIMPLE"], "index_names": ["bench_0"], "nReturned": 10000, "executionTimeMillis": 20} |
| E4 | mysql | covering | 139.8018 | 10000 | {"chosen_index": "bench_0", "access_type": "ref", "estimated_rows": 19434, "extra": "Using index", "actual_iterator_output": [{"EXPLAIN": "-> Covering index lookup on products using bench_0 (category='Books')  (cost=3329 rows=19434) (actual time=0.0593..2.82 rows=10000 loops=1)\n"}]} |
| E4 | mysql | noncovering | 165.9181 | 10000 | {"chosen_index": "bench_0", "access_type": "ref", "estimated_rows": 18294, "extra": null, "actual_iterator_output": [{"EXPLAIN": "-> Index lookup on products using bench_0 (category='Books')  (cost=3344 rows=18294) (actual time=0.691..25.5 rows=10000 loops=1)\n"}]} |
| E5 | mongodb | baseline | 1096.3782 | 50000 | null |
| E5 | mongodb | four_indexes | 1420.5124 | 50000 | null |
| E5 | mongodb | one_index | 997.9616 | 50000 | null |
| E5 | mysql | baseline | 3760.84 | 50000 | null |
| E5 | mysql | four_indexes | 5126.8829 | 50000 | null |
| E5 | mysql | one_index | 3694.1059 | 50000 | null |
| E6 | mongodb | ACTIVE | 742.079 | 80000 | {"stages": ["FETCH", "IXSCAN"], "index_names": ["bench_0"], "nReturned": 80000, "executionTimeMillis": 55} |
| E6 | mongodb | DISCONTINUED | 44.3771 | 4000 | {"stages": ["FETCH", "IXSCAN"], "index_names": ["bench_0"], "nReturned": 4000, "executionTimeMillis": 8} |
| E6 | mongodb | DRAFT | 17.8378 | 1000 | {"stages": ["FETCH", "IXSCAN"], "index_names": ["bench_0"], "nReturned": 1000, "executionTimeMillis": 2} |
| E6 | mongodb | INACTIVE | 138.749 | 15000 | {"stages": ["FETCH", "IXSCAN"], "index_names": ["bench_0"], "nReturned": 15000, "executionTimeMillis": 12} |
| E6 | mysql | ACTIVE | 2520.0897 | 80000 | {"chosen_index": "bench_0", "access_type": "ref", "estimated_rows": 49075, "extra": null, "actual_iterator_output": [{"EXPLAIN": "-> Index lookup on products using bench_0 (status='ACTIVE')  (cost=6422 rows=49075) (actual time=0.0147..76.2 rows=80000 loops=1)\n"}]} |
| E6 | mysql | DISCONTINUED | 104.403 | 4000 | {"chosen_index": "bench_0", "access_type": "ref", "estimated_rows": 4000, "extra": null, "actual_iterator_output": [{"EXPLAIN": "-> Index lookup on products using bench_0 (status='DISCONTINUED')  (cost=1400 rows=4000) (actual time=0.0305..15.4 rows=4000 loops=1)\n"}]} |
| E6 | mysql | DRAFT | 32.6665 | 1000 | {"chosen_index": "bench_0", "access_type": "ref", "estimated_rows": 1000, "extra": null, "actual_iterator_output": [{"EXPLAIN": "-> Index lookup on products using bench_0 (status='DRAFT')  (cost=350 rows=1000) (actual time=0.0164..2.37 rows=1000 loops=1)\n"}]} |
| E6 | mysql | INACTIVE | 520.8686 | 15000 | {"chosen_index": "bench_0", "access_type": "ref", "estimated_rows": 28328, "extra": null, "actual_iterator_output": [{"EXPLAIN": "-> Index lookup on products using bench_0 (status='INACTIVE')  (cost=4348 rows=28328) (actual time=0.0278..25.8 rows=15000 loops=1)\n"}]} |
| E7 | mongodb | array_index | 231.2512 | 19981 | {"stages": ["FETCH", "IXSCAN"], "index_names": ["bench_0"], "nReturned": 19981, "executionTimeMillis": 22} |
| E7 | mongodb | scan | 249.0917 | 19981 | {"stages": ["COLLSCAN"], "index_names": [], "nReturned": 19981, "executionTimeMillis": 35} |
| E7 | mysql | array_index | 664.3403 | 19981 | {"chosen_index": "bench_0", "access_type": "ref", "estimated_rows": 37144, "extra": "Using where", "actual_iterator_output": [{"EXPLAIN": "-> Filter: json'\"gaming\"' member of (cast(tags as char(32) array))  (cost=5229 rows=37144) (actual time=0.226..73.9 rows=19981 loops=1)\n    -> Index lookup on products using bench_0 (cast(tags as char(32) array)=json'\"gaming\"')  (cost=5229 rows=37144) (actual time=0.219..68.9 rows=19981 loops=1)\n"}]} |
| E7 | mysql | scan | 693.2438 | 19981 | {"chosen_index": null, "access_type": "ALL", "estimated_rows": 98150, "extra": "Using where", "actual_iterator_output": [{"EXPLAIN": "-> Filter: <cache>('gaming') member of (products.tags)  (cost=10320 rows=98150) (actual time=0.0397..50.1 rows=19981 loops=1)\n    -> Table scan on products  (cost=10320 rows=98150) (actual time=0.0255..35.6 rows=100000 loops=1)\n"}]} |

INFERRED: Interpret mechanisms from the observed access paths before timings.

E1 mysql: scan used access ALL, key None, Extra=Using where; sku used access ref, key bench_0, Extra=None. Actual iterator rows, loops and time are retained in each raw EXPLAIN ANALYZE.

E1 mongodb: scan used COLLSCAN, examined 0 keys / 100000 documents; sku used FETCH,IXSCAN, examined 1 keys / 1 documents.

E2 mysql: category used access ref, key bench_0, Extra=Using where; category_price used access range, key bench_0, Extra=Using index condition. Actual iterator rows, loops and time are retained in each raw EXPLAIN ANALYZE.

E2 mongodb: category used FETCH,IXSCAN, examined 10000 keys / 10000 documents; category_price used FETCH,IXSCAN, examined 967 keys / 967 documents.

E3 mysql: range_first used access range, key bench_0, Extra=Using index condition; Using filesort; sort_first used access ref, key bench_0, Extra=Using index condition. Actual iterator rows, loops and time are retained in each raw EXPLAIN ANALYZE.

E3 mongodb: range_first used FETCH,IXSCAN,SORT, examined 7997 keys / 50 documents; sort_first used FETCH,IXSCAN,LIMIT, examined 57 keys / 50 documents.

E4 mysql: covering used access ref, key bench_0, Extra=Using index; noncovering used access ref, key bench_0, Extra=None. Actual iterator rows, loops and time are retained in each raw EXPLAIN ANALYZE.

E4 mongodb: covering used IXSCAN,PROJECTION_COVERED, examined 10000 keys / 0 documents; noncovering used FETCH,IXSCAN,PROJECTION_SIMPLE, examined 10000 keys / 10000 documents.
Zero examined documents with index access supports coverage even when client timing is slower. Coverage does not guarantee lower wall time in this run.

E5 mysql: baseline overhead 1.000x baseline; four_indexes overhead 1.363x baseline; one_index overhead 0.982x baseline. Below-baseline values and overlapping trial ranges do not establish a speed benefit; configuration order and host variability were not randomized.

E5 mongodb: baseline overhead 1.000x baseline; four_indexes overhead 1.296x baseline; one_index overhead 0.910x baseline. Below-baseline values and overlapping trial ranges do not establish a speed benefit; configuration order and host variability were not randomized.

E6 mysql: ACTIVE used access ref, key bench_0, Extra=None; DISCONTINUED used access ref, key bench_0, Extra=None; DRAFT used access ref, key bench_0, Extra=None; INACTIVE used access ref, key bench_0, Extra=None. Actual iterator rows, loops and time are retained in each raw EXPLAIN ANALYZE.

E6 mongodb: ACTIVE used FETCH,IXSCAN, examined 80000 keys / 80000 documents; DISCONTINUED used FETCH,IXSCAN, examined 4000 keys / 4000 documents; DRAFT used FETCH,IXSCAN, examined 1000 keys / 1000 documents; INACTIVE used FETCH,IXSCAN, examined 15000 keys / 15000 documents.
These natural planner choices apply to the tested status values and this environment; they establish no universal threshold.

E7 mysql: array_index used access ref, key bench_0, Extra=Using where; scan used access ALL, key None, Extra=Using where. Actual iterator rows, loops and time are retained in each raw EXPLAIN ANALYZE.

E7 mongodb: array_index used FETCH,IXSCAN, examined 19981 keys / 19981 documents; scan used COLLSCAN, examined 0 keys / 100000 documents.

NOT ESTABLISHED: Overall DBMS superiority, physical I/O counts, a universal selectivity threshold, cold-cache behavior, production reliability, or statistical reproducibility. MySQL iterator rows and MongoDB documents/keys are distinct metrics.
