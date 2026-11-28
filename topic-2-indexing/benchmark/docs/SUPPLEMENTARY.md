# E5b / E6b reproduction

Install dependencies and open Docker Desktop as described in the [repository README](../../README.md).
Run `bench.py full` for E1–E7 followed by E5b/E6b. To run just the supplementary protocol:

```powershell
.\benchmark\.venv\Scripts\python.exe benchmark/supplementary.py --prepare
.\benchmark\.venv\Scripts\python.exe benchmark/audit_supplementary.py benchmark/results/<new-run-id>
```

`--prepare` starts the pinned containers and reloads canonical `benchmark_db.products`.
This gives E6b restorable baseline indexes after E7's MySQL array index. The runner
checks input hashes, versions, image digests, MySQL settings and MongoDB server
configuration against the [published baseline](../../evidence/20261024T095013.411115Z-e99a87/environment.public.json).
It uses the original loader and 1,000-record batches. Run one benchmark at a time.
Omit `--prepare` only when both engines already hold the canonical dataset and
`products` has only the primary indexes or supported benchmark indexes.

E5b recreates only `benchmark_db.products_write_e5b`; its contents are disposable.
The existing `products_write` and all result files are preserved. Each engine
uses the same recorded random permutation schedule (seed 2612026), with one
trial of each configuration per block. Engines run sequentially, not concurrently.
Ten blocks yield 60 insert trials. Quartiles use inclusive linear interpolation.

E6b retains the 100,000-record products data and temporarily replaces owned
secondary indexes with `bench_e6b_status`. It stores previous definitions and
restores them in a finally block. It refuses unsupported restoration definitions
before mutation. Natural and forced configurations each have 3 warmups and
7 measured full-client-consumption runs. Plans are captured separately before
warmup. The natural case has no hint; forced scans must pass plan assertions.
Natural then forced order remains fixed within each predicate; this is a limit.

The script stores failed attempts in new directories as well. If interrupted
while E6b indexes are being changed, inspect `e6b/<engine>/indexes_before.json`
and `indexes_restored.json`; do not assume finally ran after process termination.
The original harness can reconstruct indexes for any experiment. The `reset`
command rebuilds the disposable read dataset from checksummed input when needed.
No volume deletion or Docker factory reset is part of recovery.

`audit_supplementary.py` independently checks empty targets, configurations,
record counts, randomized order, raw timings, quartiles, forced-scan plans,
index restoration, before/after full-field digests and old-result SHA256 hashes.
Use `--published` with `evidence/20261025T082058.060021Z-883008` to audit the
published snapshot. That mode checks the result data and reports the historical
preservation count. Verifying the old-run hashes requires the original host's files.
`test_supplementary.py` tests failure paths using a fake engine offline; these
tests are not DBMS measurements. The operator is the person running these local
commands; no background automation or production deployment is installed.
