"""B2: Python coordinates real MySQL and MongoDB transaction conflicts."""

from concurrent.futures import ThreadPoolExecutor
import threading

from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern

from common.config import ConfigError, require_experiment_database
from common.database import connect_mysql, connect_mongodb, products_for, reset_products, stocks, runtime_info
from common.output import DemoEvidence, EventLog, demo_metadata, public_error
from b2_mysql import mysql_workers, wait_for, DockerDiagnostics, deadlock_trace_matches


def mongodb_workers(client, database, variant, log):
    """Session A/B each owns a real transaction; no with_transaction retry."""
    ready = threading.Barrier(2)
    a_updated, b_updated, conflict_finished, failed = (threading.Event() for _ in range(4))

    def worker(name):
        row = {"worker_id": name, "status": "error", "attempts": []}
        writing = False
        with client.start_session(causal_consistency=False) as session:
            try:
                collection = client[database].b2_products
                ready.wait(timeout=8)
                if name == "B":
                    wait_for(a_updated, failed)
                session.start_transaction(read_concern=ReadConcern("snapshot"), write_concern=WriteConcern(w="majority", j=True))
                order = (1,) if variant == "wait" else ((1, 2) if name == "A" else (2, 1))
                for index, product_id in enumerate(order):
                    if failed.is_set():
                        raise ConfigError("Worker khác đã lỗi; hủy transaction.")
                    writing = True
                    result = collection.update_one({"_id": product_id, "stock": {"$gte": 1}},
                                                   {"$inc": {"stock": -1}}, session=session, comment=f"B2:{variant}:{name}")
                    writing = False
                    if result.modified_count != 1:
                        raise ConfigError("Fixture không đủ hàng hoặc sai sản phẩm.")
                    log.emit(name, "UPDATED_NOT_COMMITTED", product_id=product_id, changed_count=result.modified_count)
                    if index == 0:
                        if name == "A":
                            a_updated.set()
                            wait_for(conflict_finished if variant == "wait" else b_updated, failed)
                        elif variant != "wait":
                            b_updated.set()
                            wait_for(conflict_finished, failed)
                writing = True
                session.commit_transaction()
                writing = False
                row.update(status="committed", attempts=[{"status": "committed", "decremented": list(order)}])
                log.emit(name, "COMMITTED")
            except Exception as error:
                details = public_error(error)
                if session.in_transaction:
                    try:
                        session.abort_transaction()
                    except Exception:
                        row["cleanup_error"] = True
                if details["error_code"] == 112:
                    labels = [label for label in ("TransientTransactionError", "UnknownTransactionCommitResult")
                              if error.has_error_label(label)]
                    row.update(status="aborted", attempts=[{"status": "rolled_back", "error_code": 112}], error_labels=labels)
                    log.emit(name, "WRITE_CONFLICT_112_ABORTED", error_labels=labels)
                    conflict_finished.set()
                else:
                    row.update(status="error", unknown_outcome=writing, **details)
                    failed.set()
                    ready.abort()
                    a_updated.set()
                    b_updated.set()
                    conflict_finished.set()
                    log.emit(name, "ERROR", **details)
        return row

    with ThreadPoolExecutor(max_workers=2, thread_name_prefix="B2-MongoDB") as pool:
        return list(pool.map(worker, ("A", "B"))), {}


def evaluate(dbms, variant, before, after, rows, diagnostic):
    attempts = [attempt for row in rows for attempt in row["attempts"]]
    commits = [a for a in attempts if a["status"] == "committed"]
    conflicts = [a for a in attempts if a["status"] == "rolled_back"]
    errors = sum(row["status"] == "error" or row.get("cleanup_error", False) for row in rows)
    unknown = sum(bool(row.get("unknown_outcome")) for row in rows)
    decrements = {p: sum(a["decremented"].count(p) for a in commits) for p in before}
    invariant = (before.keys() == after.keys() and all(after[p] >= 0 and before[p] - after[p] == decrements[p]
                                                    for p in before)) if not unknown else None
    expected_commits = 2 if variant == "retry" or (dbms == "mysql" and variant == "wait") else 1
    expected_conflicts = 0 if dbms == "mysql" and variant == "wait" else 1
    expected_code = 1213 if dbms == "mysql" else 112
    expected_after = ({1: 8 if dbms == "mysql" else 9, 2: 10} if variant == "wait"
                      else {1: 8, 2: 8} if variant == "retry" else {1: 9, 2: 9})
    proof = (diagnostic.get("server_wait_observed") if variant == "wait" else diagnostic.get("deadlock_trace_relevant")) if dbms == "mysql" else True
    passed = (before == {1: 10, 2: 10} and len(rows) == 2 and {r["worker_id"] for r in rows} == {"A", "B"}
              and after == expected_after and len(commits) == expected_commits and len(conflicts) == expected_conflicts
              and all(a["error_code"] == expected_code for a in conflicts) and proof
              and not errors and not unknown and not diagnostic.get("coordinator_error") and invariant is True)
    return {"stock1_before": before.get(1), "stock2_before": before.get(2), "stock1_after": after.get(1),
            "stock2_after": after.get(2), "committed_transactions": len(commits), "aborted_transactions": len(conflicts),
            "error_count": errors, "unknown_outcome_count": unknown, "invariant_pass": invariant, "scenario_pass": bool(passed)}


def run_trial(config, dbms, variant, log, diagnostic=None, hold_seconds=1, pause=False):
    reset_products(config, dbms, products_for("b2"), table="b2_products", b2=True)
    before = stocks(config, dbms, table="b2_products", b2=True)
    if before != {1: 10, 2: 10}:
        raise ConfigError("Reset B2 không đúng 10/10.")
    log.emit("MAIN", "BEFORE", stocks=before)
    if pause:
        input(f"{dbms.upper()} b2_products=10/10. Chụp dữ liệu ban đầu, nhấn Enter để chạy: ")
    client, trace = None, None
    try:
        if dbms == "mysql":
            rows, details = mysql_workers(config, variant, diagnostic, log, hold_seconds)
        else:
            client = connect_mongodb(config, b2=True)
            rows, details = mongodb_workers(client, config["mongodb"]["database"], variant, log)
        if dbms == "mysql" and variant != "wait":
            trace = diagnostic.innodb_status()
            ids = [row.get("connection_id") for row in rows]
            details["deadlock_trace_relevant"] = None not in ids and deadlock_trace_matches(trace, ids)
            log.emit("MONITOR", "DEADLOCK_TRACE", relevant=details["deadlock_trace_relevant"])

        if variant == "retry" and not any(r["status"] == "error" or r.get("unknown_outcome") or r.get("cleanup_error") for r in rows):
            log.emit("MAIN", "BEFORE_APPLICATION_RETRY", stocks=stocks(config, dbms, table="b2_products", b2=True))
            victims = [row for row in rows if row["status"] == "aborted"]
            if len(victims) != 1:
                raise ConfigError("Không xác định được một transaction để retry.")
            victim = victims[0]
            log.emit(victim["worker_id"], "RETRY_WHOLE_TRANSACTION")
            if dbms == "mysql":
                connection = connect_mysql(config)
                try:
                    connection.begin()
                    with connection.cursor() as cursor:
                        for product_id in (1, 2):
                            cursor.execute("UPDATE b2_products SET stock=stock-1 WHERE id=%s AND stock>=1", (product_id,))
                            if cursor.rowcount != 1:
                                raise ConfigError("Retry không cập nhật được sản phẩm.")
                    connection.commit()
                except BaseException:
                    connection.rollback()
                    raise
                finally:
                    connection.close()
            else:
                collection = client[config["mongodb"]["database"]].b2_products
                with client.start_session(causal_consistency=False) as session:
                    session.start_transaction(read_concern=ReadConcern("snapshot"), write_concern=WriteConcern(w="majority", j=True))
                    try:
                        for product_id in (1, 2):
                            result = collection.update_one({"_id": product_id, "stock": {"$gte": 1}},
                                                           {"$inc": {"stock": -1}}, session=session)
                            if result.modified_count != 1:
                                raise ConfigError("Retry không cập nhật được sản phẩm.")
                        session.commit_transaction()
                    finally:
                        if session.in_transaction:
                            session.abort_transaction()
            victim["status"] = "committed"
            victim["attempts"].append({"status": "committed", "decremented": [1, 2]})
            log.emit(victim["worker_id"], "RETRY_COMMITTED")
        after = stocks(config, dbms, table="b2_products", b2=True)
        log.emit("MAIN", "AFTER", stocks=after)
        return {"dbms": dbms, "variant": variant, "summary": evaluate(dbms, variant, before, after, rows, details),
                "workers": rows, "diagnostic": details}, trace
    finally:
        if client is not None:
            client.close()


def run_suite(config, selected, variant="all", repetitions=1, *, save=False, quiet=False, hold_seconds=1, pause=False):
    variants = ("wait", "detect") if variant == "all" else (variant,)
    if any(v not in ("wait", "detect", "retry") for v in variants) or repetitions < 1:
        raise ConfigError("B2 dùng wait/detect/retry/all và số lượt dương.")
    for dbms in selected:
        require_experiment_database(config[dbms]["database"])
    evidence = DemoEvidence(config, "transactions", "-".join(selected), enabled=save, stage="B2-python")
    if evidence.path:
        print(f"Thư mục kết quả: {evidence.path}", flush=True)
    metadata = demo_metadata(config, "b2", selected, 2, 10, repetitions)
    metadata.update(table_collection="b2_products", mongodb_b2_endpoint="rsB2; default port 27019")
    metadata["implementation"] = "compact-python"
    metadata.pop("application_retry_count")  # Actual attempts are recorded per worker.
    metadata["application_retry_limit"] = 1 if variant == "retry" else 0
    metadata["mongodb_transaction_options"] = {"read_concern": "snapshot", "write_concern": {"w": "majority", "j": True}}
    evidence.save_json("metadata.json", metadata)
    report = {"ok": False, "trials": []}
    try:
        diagnostic = None
        for dbms in selected:
            metadata["runtime"][dbms] = runtime_info(config, dbms, b2=True)
        evidence.save_json("metadata.json", metadata)
        if "mysql" in selected:
            diagnostic = DockerDiagnostics()
            diagnostic.verify_server(metadata["runtime"]["mysql"]["server_uuid"])
        for dbms in selected:
            for name in variants:
                for repetition in range(1, repetitions + 1):
                    print(f"\n{dbms.upper()} B2 {name} | lượt {repetition}", flush=True)
                    log = EventLog(verbose=not quiet)
                    trial, trace = run_trial(config, dbms, name, log, diagnostic, hold_seconds, pause)
                    trial["repetition"] = repetition
                    evidence.save_trial(trial, log.events)
                    if trace is not None:
                        evidence.save_json(f"raw/diagnostic-{dbms}-{name}-{repetition}.json", trial["diagnostic"])
                        if evidence.path:
                            (evidence.path / f"raw/innodb-status-{name}-{repetition}.txt").write_text(trace, encoding="utf-8")
                    report["trials"].append({"dbms": dbms, "variant": name, "repetition": repetition, **trial["summary"]})
                    s = trial["summary"]
                    print(f"committed={s['committed_transactions']}, aborted={s['aborted_transactions']}, "
                          f"stock=({s['stock1_after']}, {s['stock2_after']}) | DEMO {'PASS' if s['scenario_pass'] else 'FAIL'} | "
                          f"INVARIANT {'PASS' if s['invariant_pass'] is True else 'FAIL/UNKNOWN'}", flush=True)
                    evidence.save_json("summary.json", report)
                    if not s["scenario_pass"]:
                        raise ConfigError("B2 sai kết quả; dừng trước lượt reset tiếp theo.")
                    if pause:
                        input("Chụp log và dữ liệu sau thực nghiệm; nhấn Enter để tiếp tục: ")
        report["ok"] = True
    except Exception as error:
        report["fatal_error"] = public_error(error)
        print(str(error) if isinstance(error, ConfigError) else f"ERROR: {public_error(error)}", flush=True)
    evidence.save_json("summary.json", report)
    if evidence.path:
        print(f"Evidence: {evidence.display_path}")
    return report
