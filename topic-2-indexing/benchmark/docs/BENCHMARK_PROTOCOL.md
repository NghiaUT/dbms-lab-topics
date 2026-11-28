# Measurement contract

Inputs are the supplied CSV and NDJSON. The verifier checks the SHA256 manifest,
compares every logical record between formats, and checks the supplied distribution
summary and fixed assignment invariants. A contradiction aborts before data loading.
The supplied generator is never invoked and canonical files are never modified.

Read cases run sequentially: save previous indexes, remove owned secondary indexes,
create the exact case indexes, analyze the MySQL table, save current indexes, check
100,000 records, save natural plans, execute three discarded warmups, then seven
client-consumed measurements. Queries return every requested row/document. Client
wall time includes network transfer and driver decoding. Plan times are separate
server observations. No index hints, cache flushing, durability changes, or fastest
run selection are used. Plans precede warmups; explain execution itself warms caches.
MySQL raw result sets from EXPLAIN (traditional, JSON and ANALYZE) are saved without
rewriting their returned fields. MongoDB's complete explain result is serialized.
Neither storage engine exposes identical physical row/document/key metrics; unknown
metrics stay null. Actual MySQL iterator rows/time/loops remain in the raw tree.

E5 parses the same ordered IDs 1..50,000 before timing. It uses 1,000-record ordered
batches, indexes created before insertion, fresh empty targets per trial, five trials
per configuration, and default durable settings. MySQL autocommits each driver call;
PyMySQL may split a batch into statements. MongoDB uses acknowledged default writes
with server journaling defaults; the recorded configuration is part of the evidence.
These transport/commit differences prohibit absolute cross-engine write comparisons.

Within-engine index overhead is median indexed insertion time / median baseline time.
Storage sizes are engine estimates at the sampled instant, not physical I/O measures.
Fixed configuration order can introduce temporal/cache effects; seven warm measurements
are demonstrations of access mechanisms, not randomized statistical performance trials.

Interpret reports in evidence order: access path, examined counters, fetch/coverage/sort,
then timings. No universal engine winner or selectivity crossover is established.

MySQL E7 uses genuine `CAST(tags AS CHAR(32) ARRAY)` and `MEMBER OF`, following the
[MySQL CREATE INDEX documentation](https://dev.mysql.com/doc/refman/8.0/en/create-index.html#create-index-multi-valued).
The installed server's acceptance and natural plan remain the capability oracle.
E7 sets MySQL's connection collation to `utf8mb4_0900_bin` before both its scan and
MVI configurations because string-array casts require a supported binary collation.
The ASCII tag predicate and canonical data stay the same. No forced plan is used.
