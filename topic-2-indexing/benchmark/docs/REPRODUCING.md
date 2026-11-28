# Reproduction and recovery

Install Python dependencies and Docker Desktop, then follow the full-protocol commands
in the [repository README](../../README.md). Start Docker Desktop first and ensure the
Linux engine is reachable.
Reserve localhost ports 13306 and 27018 for this Compose project. `doctor` fails if
either database cannot be reached with the local credentials. It saves input checks,
driver/server/Docker metadata, storage engine, configuration and available disk space.
Windows CIM hardware queries may require host permission; errors remain explicit.

The first run resolved official tags `mysql:8.4` and `mongo:8.0`; Compose defaults and
.env.example are now pinned to those observed digests. Each live environment record
saves actual versions, image IDs and repository digests. To reconstruct a prior run,
put its `image_locks.mysql` and
`image_locks.mongodb` values into `MYSQL_IMAGE` and `MONGO_IMAGE` in benchmark/.env.
Retain the environment record alongside results. Docker VM resources and host workload
also affect timings. Match these before interpreting timing differences.

`reset` restores the canonical schema/collection, loads both files, and checks counts,
distributions, selected predicates, cross-engine samples, and baseline indexes.
`experiment --e N` verifies loaded data and reconstructs its own indexes, independently
of prior experiment index state. It requires a successful initial reset.
E5 uses a separate disposable `products_write` target and leaves the read dataset intact.

For a full-field independent check, run:

```powershell
benchmark/.venv/Scripts/python.exe benchmark/verify_server_digest.py benchmark/results/<run-id>/full_data_digest.json
```

This streams all 100,000 rows/documents in ID order and compares a normalized SHA256
of every field with the canonical CSV. The fixed schema uses second-resolution UTC
timestamps and at most two decimal places, which the digest normalization preserves.

On failure inspect `run_status.json`, fix the prerequisite, and run the command again.
Evidence directories are never reused. Preserve failed evidence. Reset is the recovery
path for partial loads; `up` reconnects existing project volumes. Do not use volume prune
or delete unrelated containers. Do not change .env credentials without planning recovery
of the corresponding volumes. The operator is whoever runs the local commands; there
is no background monitoring or production deployment.
