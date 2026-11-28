"""B1: two workers perform conditional updates on the last product."""

from concurrent.futures import ThreadPoolExecutor
import threading

from common.config import ConfigError, require_experiment_database
from common.database import connect_mysql, connect_mongodb, products_for, reset_products, stocks, runtime_info
from common.output import DemoEvidence, EventLog, demo_metadata, public_error


def run_workers(config, dbms, client, workers, log, *, sync_timeout=5):
    ready = threading.Barrier(workers)

    def worker(index):
        row = {"worker_id": f"W{index+1}", "status": "error", "changed_count": None, "unknown_outcome": False}
        connection, writing = None, False
        try:
            if dbms == "mysql":
                connection = connect_mysql(config)
                with connection.cursor() as cursor:
                    cursor.execute("SELECT CONNECTION_ID() AS connection_id")
                    log.emit(row["worker_id"], "CONNECTED", **cursor.fetchone())
            else:
                log.emit(row["worker_id"], "CONNECTED", connection_model="shared MongoClient pool")
            ready.wait(timeout=sync_timeout)
            log.emit(row["worker_id"], "CONDITIONAL_UPDATE")
            writing = True
            if dbms == "mysql":
                with connection.cursor() as cursor:
                    cursor.execute("UPDATE products SET stock=stock-1 WHERE id=1 AND stock>=1")
                    changed, matched = cursor.rowcount, None
            else:
                result = client[config["mongodb"]["database"]].products.update_one(
                    {"_id": 1, "stock": {"$gte": 1}}, {"$inc": {"stock": -1}})
                changed, matched = result.modified_count, result.matched_count
            writing = False
            if changed not in (0, 1):
                raise ConfigError("Số bản ghi cập nhật không hợp lệ.")
            row.update(status="success" if changed == 1 else "out_of_stock", changed_count=changed, matched_count=matched)
            log.emit(row["worker_id"], "RESERVED" if changed else "OUT_OF_STOCK", changed_count=changed, matched_count=matched)
        except Exception as error:
            row.update(status="error", unknown_outcome=writing, **public_error(error))
            ready.abort()
            log.emit(row["worker_id"], "ERROR", **public_error(error))
        finally:
            if connection is not None:
                try:
                    connection.close()
                except Exception:
                    row["cleanup_error"] = True
        return row

    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="B1") as pool:
        return list(pool.map(worker, range(workers)))


def evaluate(workers, before, after, rows):
    success = sum(r["status"] == "success" for r in rows)
    rejected = sum(r["status"] == "out_of_stock" for r in rows)
    unknown = sum(bool(r.get("unknown_outcome")) for r in rows)
    errors = sum(r["status"] == "error" and not r.get("unknown_outcome") for r in rows)
    invariant = before - after == success and after >= 0 if not unknown else None
    complete = len(rows) == workers and len({r["worker_id"] for r in rows}) == workers
    passed = (complete and not errors and not unknown and not any(r.get("cleanup_error") for r in rows)
              and success == min(before, workers) and rejected == workers - success and invariant is True
              and all(r.get("changed_count") == (1 if r["status"] == "success" else 0) for r in rows))
    return {"stock_before": before, "stock_after": after, "success_count": success, "out_of_stock_count": rejected,
            "error_count": errors, "unknown_outcome_count": unknown, "invariant_pass": invariant, "scenario_pass": bool(passed)}


def run_suite(config, selected, workers=2, initial_stock=1, repetitions=1, *, save=False, quiet=False, pause=False):
    for dbms in selected:
        require_experiment_database(config[dbms]["database"])
    evidence = DemoEvidence(config, "safe", "-".join(selected), enabled=save, stage="B1-python")
    metadata = demo_metadata(config, "safe", selected, workers, initial_stock, repetitions)
    metadata["implementation"] = "compact-python"
    report = {"ok": False, "trials": []}
    try:
        for dbms in selected:
            metadata["runtime"][dbms] = runtime_info(config, dbms)
            for repetition in range(1, repetitions + 1):
                print(f"\n{dbms.upper()} safe | workers={workers} | stock={initial_stock} | lượt {repetition}")
                reset_products(config, dbms, products_for("safe", initial_stock=initial_stock))
                before = stocks(config, dbms).get(1)
                if before != initial_stock:
                    raise ConfigError("Reset B1 không đúng stock đầu.")
                log = EventLog(verbose=not quiet)
                log.emit("MAIN", "BEFORE", stock=before)
                if pause:
                    input("Chụp dữ liệu ban đầu; nhấn Enter để chạy: ")
                client = connect_mongodb(config) if dbms == "mongodb" else None
                try:
                    rows = run_workers(config, dbms, client, workers, log)
                finally:
                    if client is not None:
                        client.close()
                after = stocks(config, dbms).get(1)
                log.emit("MAIN", "AFTER", stock=after)
                summary = evaluate(workers, before, after, rows)
                trial = {"dbms": dbms, "variant": "safe", "repetition": repetition, "workers": rows, "summary": summary}
                evidence.save_trial(trial, log.events)
                report["trials"].append({"dbms": dbms, "repetition": repetition, **summary})
                evidence.save_json("summary.json", report)
                print(f"success={summary['success_count']}, hết hàng={summary['out_of_stock_count']}, "
                      f"error={summary['error_count']}, unknown={summary['unknown_outcome_count']}, stock={after}")
                print(f"DEMO {'PASS' if summary['scenario_pass'] else 'FAIL'} | INVARIANT {'PASS' if summary['invariant_pass'] is True else 'FAIL/UNKNOWN'}")
                if not summary["scenario_pass"]:
                    raise ConfigError("B1 sai kết quả; dừng trước lượt reset tiếp theo.")
                if pause:
                    input("Chụp log và dữ liệu sau chạy; nhấn Enter để tiếp tục: ")
        report["ok"] = True
    except Exception as error:
        report["error"] = public_error(error)
        print(str(error) if isinstance(error, ConfigError) else f"ERROR: {public_error(error)}")
    evidence.save_json("metadata.json", metadata)
    evidence.save_json("summary.json", report)
    if evidence.path:
        print(f"Evidence: {evidence.display_path}")
    return report
