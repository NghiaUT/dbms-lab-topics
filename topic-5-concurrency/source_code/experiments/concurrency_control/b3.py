"""B3: native DB updates, thread scheduling, workloads and metrics in one file."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import math
import random
import statistics
import threading
import time

from pymongo.write_concern import WriteConcern

from common.config import ConfigError, require_experiment_database
from common.database import connect_mysql, connect_mongodb, products_for, reset_products, stocks, runtime_info
from common.output import DemoEvidence, demo_metadata, write_csv, public_error


def run_requests(config, dbms, client, requests, workers):
    """Worker i processes request indices i, i+workers, i+2*workers, ... ."""
    clock, finished, errors = {}, [0] * workers, [None] * workers
    stop = threading.Event()

    def start_timer():
        clock["start"] = time.perf_counter()

    ready = threading.Barrier(workers, action=start_timer)

    def worker(index):
        rows, connection = [], None
        try:
            if dbms == "mysql":
                connection = connect_mysql(config)
            else:
                collection = client[config["mongodb"]["database"]].products.with_options(write_concern=WriteConcern(w=1, j=True))
                client.admin.command("ping")
            ready.wait(timeout=30)
            for request_id in range(index, len(requests), workers):
                if stop.is_set():
                    break
                product_id = requests[request_id]
                row = {"request_id": request_id, "worker_id": index + 1, "product_id": product_id,
                       "status": "error", "changed_count": None, "matched_count": None,
                       "app_retry_count": 0, "error_type": None, "error_code": None}
                started = time.perf_counter()
                try:
                    if dbms == "mysql":
                        with connection.cursor() as cursor:
                            cursor.execute("UPDATE products SET stock=stock-1 WHERE id=%s AND stock>=1", (product_id,))
                            changed, matched = cursor.rowcount, None
                    else:
                        result = collection.update_one({"_id": product_id, "stock": {"$gte": 1}}, {"$inc": {"stock": -1}})
                        changed, matched = result.modified_count, result.matched_count
                    row.update(changed_count=changed, matched_count=matched, status="success" if changed == 1 else "out_of_stock")
                except Exception as error:
                    row.update(public_error(error))
                    row["status"] = "error" if row["error_code"] in (1205, 1213) else "unknown_outcome"
                    stop.set()
                row["latency_ms"] = (time.perf_counter() - started) * 1000
                rows.append(row)
            finished[index] = time.perf_counter()
        except Exception as error:
            errors[index] = public_error(error)
            stop.set()
            ready.abort()
        finally:
            if connection is not None:
                try:
                    connection.close()
                except Exception as error:
                    errors[index] = public_error(error)
                    stop.set()
        return rows

    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="B3") as pool:
        batches = list(pool.map(worker, range(workers)))
    duration = max(finished) - clock["start"] if "start" in clock else None
    return [row for batch in batches for row in batch], duration, [error for error in errors if error]


def run_trial(config, dbms, workload, workers, repetition, count, warmup_count, metadata, *, save):
    seed = config["experiment"]["seed"]
    requests = workload_requests(workload, count, seed)
    warmup = workload_requests(workload, warmup_count, seed + 1)
    evidence = DemoEvidence(config, f"benchmark-{workload}-w{workers}-r{repetition}", dbms,
                            enabled=save, stage="B3-python")
    evidence.save_json("metadata.json", {**metadata, "dbms": dbms, "workers": workers,
                       "workload": workload, "repetition": repetition, "request_checksum_sha256": request_checksum(requests)})
    phases, measurements, stock_snapshots = {}, [], {}
    resource = None
    try:
        resource = connect_mongodb(config) if dbms == "mongodb" else None
        for phase, jobs in (("warmup", warmup), ("measured", requests)):
            if not jobs:
                continue
            fixture = products_for(f"benchmark-{workload}", total_operations=max(count, len(jobs)))
            reset_products(config, dbms, fixture)
            before = stocks(config, dbms)
            if before != {p["id"]: p["stock"] for p in fixture}:
                raise ConfigError("Reset không khớp dữ liệu đầu vào.")
            rows, duration, errors = run_requests(config, dbms, resource, jobs, workers)
            measurements.extend({"phase": phase, **row} for row in rows)
            try:
                after = stocks(config, dbms)
            except Exception as error:
                after = {}
                errors.append(public_error(error))
            phases[phase] = evaluate_benchmark(jobs, workers, before, after, rows, duration, errors)
            stock_snapshots[f"{phase}_before"], stock_snapshots[f"{phase}_after"] = before, after
            if not phases[phase]["valid_run"]:
                break  # Giữ nguyên DB khi có lỗi, không reset sang pha/lượt tiếp theo.
    except Exception as error:
        phases["error"] = public_error(error)
    finally:
        if resource is not None:
            try:
                resource.close()
            except Exception as error:
                phases["error"] = public_error(error)
    summary = phases.get("measured", evaluate_benchmark(requests, workers, {}, {}, [], None))
    if "error" in phases:
        summary["valid_run"] = False
    report = {"dbms": dbms, "workload": workload, "workers": workers, "repetition": repetition,
              "summary": summary, "phases": phases, "evidence_path": evidence.display_path}
    evidence.save_json("summary.json", report)
    evidence.save_json("raw/stocks.json", stock_snapshots)
    if evidence.path:
        write_csv(evidence.path / "raw/measurements.csv", measurements)
        write_csv(evidence.path / "tables/summary.csv", [summary])
    return report


def validate_options(config, selected, workers, workloads, count, warmup_count, repetitions):
    if not workloads or any(w not in ("hotspot", "distributed") for w in workloads):
        raise ConfigError("Workload cần là hotspot/distributed.")
    if not workers or any(type(n) is not int or not 1 <= n <= 100 for n in workers) or len(set(workers)) != len(workers):
        raise ConfigError("Workers cần là danh sách 1–100, không trùng.")
    if not max(workers) <= count <= 1000000 or not 0 <= warmup_count <= 1000000 or not 1 <= repetitions <= 20:
        raise ConfigError("Cần N >= workers, N <= 1000000, warmup >= 0, repetitions 1–20.")
    for dbms in selected:
        require_experiment_database(config[dbms]["database"])
    if "mongodb" in selected and config["mongodb"]["max_pool_size"] < max(workers):
        raise ConfigError("MongoDB max_pool_size phải >= workers.")


def run_suite(config, selected, workers, workloads, count, warmup_count=1000, repetitions=1, *, save=False):
    validate_options(config, selected, workers, workloads, count, warmup_count, repetitions)
    evidence = DemoEvidence(config, "benchmark-suite", "-".join(selected), enabled=save, stage="B3-python")
    metadata = demo_metadata(config, "benchmark", selected, workers, count, repetitions)
    metadata.update(stage="B3", implementation="compact-python", total_operations=count, warmup_operations=warmup_count)
    report = {"ok": True, "trials": []}
    try:
        for dbms in selected:
            metadata["runtime"][dbms] = runtime_info(config, dbms)
            if dbms == "mongodb":
                metadata["runtime"][dbms]["write_concern"] = {"w": 1, "j": True}
        evidence.save_json("metadata.json", metadata)
        for repetition in range(1, repetitions + 1):
            order = selected if repetition % 2 else tuple(reversed(selected))
            for workload in workloads:
                for worker_count in workers:
                    for dbms in order:
                        print(f"\n{dbms.upper()} {workload} | workers={worker_count} | N={count} | lượt {repetition}", flush=True)
                        trial = run_trial(config, dbms, workload, worker_count, repetition, count, warmup_count, metadata, save=save)
                        report["trials"].append(trial)
                        summary = trial["summary"]
                        print(f"success={summary['success_count']}/{count}, hết hàng={summary['out_of_stock_count']}, "
                              f"error={summary['error_count']}, unknown={summary['unknown_outcome_count']}", flush=True)
                        if not summary["valid_run"]:
                            raise ConfigError("INVALID: dừng benchmark, xem evidence trước khi reset/chạy lại.")
                        print(f"VALID | throughput={summary['throughput_success_ops_s']:.2f} ops/s | "
                              f"median={summary['success_median_ms']:.2f} ms | p95={summary['success_p95_ms']:.2f} ms", flush=True)
    except Exception as error:
        report.update(ok=False, error=public_error(error))
        print(str(error) if isinstance(error, ConfigError) else f"ERROR: {public_error(error)}")
    evidence.save_json("summary.json", report)
    if evidence.path:
        write_csv(evidence.path / "tables/summary.csv", [{"dbms": t["dbms"], "workload": t["workload"],
                  "workers": t["workers"], "repetition": t["repetition"], "evidence_path": t["evidence_path"],
                  **t["summary"]} for t in report["trials"]])
        print(f"Evidence: {evidence.display_path}")
    return report


def workload_requests(workload, count, seed, product_count=1000):
    if workload not in ("hotspot", "distributed") or type(count) is not int or count < 0:
        raise ConfigError("Workload hoặc số request không hợp lệ.")
    requests = [1] * count if workload == "hotspot" else [1 + i % product_count for i in range(count)]
    random.Random(seed).shuffle(requests)
    return requests


def request_checksum(requests):
    return hashlib.sha256(json.dumps(requests, separators=(",", ":")).encode()).hexdigest()


def latency_stats(values):
    ordered = sorted(values)
    return {"median_ms": statistics.median(ordered) if ordered else None,
            "p95_ms": ordered[math.ceil(0.95 * len(ordered)) - 1] if ordered else None}


def evaluate_benchmark(requests, workers, before, after, records, duration_s, lifecycle_errors=()):
    statuses = Counter(row["status"] for row in records)
    success = statuses["success"]
    unknown = statuses["unknown_outcome"]
    complete = (len(records) == len(requests) and
                {row["request_id"] for row in records} == set(range(len(requests))) and
                all(0 <= row["request_id"] < len(requests) and
                    row["product_id"] == requests[row["request_id"]] and
                    row["worker_id"] == 1 + row["request_id"] % workers for row in records))
    accepted = Counter(row["product_id"] for row in records if row["status"] == "success")
    invariant = (before.keys() == after.keys() and all(value >= 0 for value in after.values()) and
                 all(before[key] - after[key] == accepted[key] for key in before) and
                 not (accepted.keys() - before.keys())) if before and after and not unknown else None
    changed_valid = all(row.get("changed_count") == (1 if row["status"] == "success" else 0)
                        for row in records if row["status"] in ("success", "out_of_stock"))
    timing_valid = duration_s is not None and math.isfinite(duration_s) and duration_s > 0 and all(
        math.isfinite(row["latency_ms"]) and row["latency_ms"] >= 0 for row in records)
    valid = bool(complete and changed_valid and timing_valid and invariant is True and not lifecycle_errors
                 and success == len(requests) and not statuses["out_of_stock"] and not statuses["error"]
                 and not unknown and sum(statuses.values()) == success)
    result = {"request_count": len(records), "expected_request_count": len(requests), "success_count": success,
              "out_of_stock_count": statuses["out_of_stock"], "error_count": statuses["error"],
              "unknown_outcome_count": unknown, "lifecycle_error_count": len(lifecycle_errors),
              "missing_request_count": len(set(range(len(requests))) - {r["request_id"] for r in records}),
              "app_retry_count": 0, "duration_s": duration_s,
              "throughput_success_ops_s": success / duration_s if timing_valid else None,
              "requests_complete": complete, "invariant_pass": invariant, "valid_run": valid}
    for label, rows in (("all", records), ("success", [r for r in records if r["status"] == "success"]),
                        ("failure", [r for r in records if r["status"] not in ("success", "out_of_stock")])):
        result.update({f"{label}_{key}": value for key, value in
                       latency_stats([row["latency_ms"] for row in rows]).items()})
    return result
