# Indexing Benchmark Dataset

## Purpose
One deterministic logical dataset shared by MySQL/InnoDB and MongoDB/WiredTiger
for the indexing comparison experiments.

## Dataset identity
- Rows/documents: 100,000
- PRNG seed: 2612026
- Primary identifiers: MySQL `id`, MongoDB `_id` use the same integer value
- Unique high-cardinality key: `sku`
- Categories: 10, exactly 10,000 records each
- Status distribution:
  - ACTIVE: 80,000 (80%)
  - INACTIVE: 15,000 (15%)
  - DISCONTINUED: 4,000 (4%)
  - DRAFT: 1,000 (1%)
- Price: deterministic pseudo-random uniform values from 5.00 to 1000.00
- created_at: deterministic pseudo-random timestamps from 2024-01-01 through 2025-12-31
- tags: array of 1-4 values; common tags intentionally support multikey / multi-valued indexing demos
- description: intentionally non-indexed moderate-width payload for covering-index comparisons

Observed in this generated dataset:
- Electronics rows with price 100-200: 967
- Electronics rows with price 100-900: 7,997
- Tag `gaming`: 19,981
- Tag `sale`: 36,100
- Tag `portable`: 25,009

## Files
- `products.csv`: canonical relational import file
- `products.ndjson`: same logical records in MongoDB Extended JSON, one document per line
- `mysql_schema.sql`: clean MySQL table definition; only the PK exists initially
- `mongodb_setup.js`: clean MongoDB collection helper
- `generate_dataset.py`: deterministic generator
- `distribution_summary.json`: generated-distribution checks

## Schema
Fields:
- `id` / `_id`: integer primary identifier
- `sku`: unique logical SKU; high selectivity
- `name`: display name
- `category`: 10 balanced values
- `price`: decimal / numeric range field
- `status`: skewed categorical field for selectivity tests
- `created_at`: sort/range field
- `rating`: filler numeric field
- `tags`: JSON/BSON array for Experiment 7
- `description`: non-indexed payload to make fetch-vs-covering differences observable

## Benchmark protocol

### Environment
1. Use the same physical machine for both DBMSs.
2. Record exact MySQL, MongoDB, OS, RAM, CPU, and storage versions/configuration.
3. Do not change durability settings between compared configurations unless explicitly documenting the change.
4. Use the same logical dataset files and record count.

### Reset discipline
For every experiment:
1. Start from the same 100,000-record dataset.
2. Drop indexes not part of the current configuration.
3. Create only the index(es) needed for that configuration.
4. Refresh statistics where appropriate (`ANALYZE TABLE products` on MySQL).
5. Verify record count = 100,000 before measurement.

### Read-query measurement
For each configuration:
1. Capture the execution plan before timing conclusions.
2. Warm-up: execute the exact query 3 times; do not record these timings.
3. Measured runs: execute 7 times.
4. Report median time; optionally report min/max as variability bounds.
5. Do not alternate configurations run-by-run. Complete one configuration, reset, then run the other.
6. Primary evidence:
   - MySQL: access/iterator type, chosen key, estimated rows, actual rows/time, `Using index`, `Using filesort` where relevant.
   - MongoDB: winning plan stages, `nReturned`, `totalKeysExamined`, `totalDocsExamined`, `executionTimeMillis`.
7. Timing supports the mechanism; it does not replace execution-plan evidence.

### Write measurement (Experiment 5)
1. Use a separate empty table/collection for each trial.
2. Create the intended secondary indexes before inserting.
3. Insert the same ordered 50,000-record slice (`id` 1..50,000) in every trial.
4. Use the same batch size for all configurations within each DBMS.
5. Repeat each configuration 5 times from a fresh empty target.
6. Report median wall-clock insertion time.
7. Normalize within each DBMS:
   `write_overhead = median_time_with_indexes / median_time_baseline`
8. Record index/storage size after load if available.
9. Do not use absolute MySQL-vs-MongoDB insertion time alone to claim one DBMS is intrinsically faster.

## Experiment mapping

### E1 — Scan vs Single Index
Query key: `sku = 'SKU-0054321'`
Compare no `sku` index vs an index on `sku`.
Expected mechanism: full scan -> narrow index lookup.

### E2 — Single vs Compound
Query:
`category = 'Electronics' AND price BETWEEN 100 AND 200`
Compare:
- only `(category)`
- only `(category, price)`
Expected mechanism: compound index reduces candidate rows/docs before fetch.

### E3 — Field Ordering / Sort Trade-off
Query:
`category = 'Electronics' AND price BETWEEN 100 AND 900 ORDER BY created_at DESC LIMIT 50`
Compare:
- `(category, created_at DESC, price)`  [sort-friendly]
- `(category, price, created_at DESC)`  [range-first]
Inspect sort/filesort stages and keys/rows examined. Do not assume one plan wins before measurement.

### E4 — Non-covering vs Covering
Use the same query:
`SELECT name, price FROM products WHERE category = 'Books'`
Equivalent MongoDB projection excludes `_id`.
Compare:
- `(category, price)`
- `(category, price, name)`
Expected mechanism:
- MySQL: bookmark lookup -> covering access
- MongoDB: FETCH -> covered query, `totalDocsExamined = 0`

### E5 — Write Amplification
Compare insertion into fresh targets with:
- 0 secondary indexes
- 1 secondary index
- 4 secondary indexes
Recommended four: `sku`, `category`, `price`, `created_at`
Report normalized slowdown and index/storage growth.

### E6 — Selectivity Sweep
Create an index on `status`.
Run the same query shape for:
- DRAFT ~= 1%
- DISCONTINUED ~= 4%
- INACTIVE ~= 15%
- ACTIVE ~= 80%
Observe natural optimizer/planner choices. Do not predeclare a universal selectivity threshold.

### E7 — Array Indexing
Use `tags`.
MongoDB: multikey index on `tags`.
MySQL: JSON multi-valued index if supported by your installed MySQL version.
Use `gaming` as the demo tag.
This is a feature/mechanism comparison, not a simplistic absolute-speed contest.
