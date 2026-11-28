OBSERVED: Results below come from saved raw evidence. Times are client wall milliseconds.

| Experiment | Engine | Configuration | Median ms | Count | Plan |
|---|---|---|---:|---:|---|
| E5 | mongodb | baseline | 1096.3782 | 50000 | null |
| E5 | mongodb | four_indexes | 1420.5124 | 50000 | null |
| E5 | mongodb | one_index | 997.9616 | 50000 | null |
| E5 | mysql | baseline | 3760.84 | 50000 | null |
| E5 | mysql | four_indexes | 5126.8829 | 50000 | null |
| E5 | mysql | one_index | 3694.1059 | 50000 | null |

INFERRED: Interpret mechanisms from the observed access paths before timings.

E5 mysql: baseline overhead 1.000x baseline; four_indexes overhead 1.363x baseline; one_index overhead 0.982x baseline. Below-baseline values and overlapping trial ranges do not establish a speed benefit; configuration order and host variability were not randomized.

E5 mongodb: baseline overhead 1.000x baseline; four_indexes overhead 1.296x baseline; one_index overhead 0.910x baseline. Below-baseline values and overlapping trial ranges do not establish a speed benefit; configuration order and host variability were not randomized.

NOT ESTABLISHED: Overall DBMS superiority, physical I/O counts, a universal selectivity threshold, cold-cache behavior, production reliability, or statistical reproducibility. MySQL iterator rows and MongoDB documents/keys are distinct metrics.
