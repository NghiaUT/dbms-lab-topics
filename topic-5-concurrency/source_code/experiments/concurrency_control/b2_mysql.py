"""B2 MySQL: two worker transactions, server lock waits and deadlock trace."""

from concurrent.futures import ThreadPoolExecutor
import json
import re
import subprocess
import threading
import time

from common.config import ConfigError, PROJECT_ROOT
from common.database import connect_mysql
from common.output import public_error


def wait_for(event, failed, timeout=8):
    if not event.wait(timeout=timeout) or failed.is_set():
        raise ConfigError("Không hoàn thành được lịch đồng bộ B2.")


def mysql_workers(config, variant, diagnostic, log, hold_seconds):
    """Two MySQL connections: same-row wait, or opposite-order deadlock."""
    ready, first_updates = threading.Barrier(2), threading.Barrier(2)
    held, requested, release, failed = (threading.Event() for _ in range(4))
    rows = {name: {"worker_id": name, "status": "error", "attempts": []} for name in ("A", "B")}

    def worker(name):
        row, connection, writing = rows[name], None, False
        try:
            worker_config = {**config, "mysql": {**config["mysql"],
                             "read_timeout": max(config["mysql"]["read_timeout"], int(hold_seconds) + 20)}}
            connection = connect_mysql(worker_config)
            with connection.cursor() as cursor:
                cursor.execute("SET SESSION innodb_lock_wait_timeout=%s", (int(hold_seconds) + 16,))
                cursor.execute("SELECT CONNECTION_ID() AS connection_id")
                row["connection_id"] = cursor.fetchone()["connection_id"]
                log.emit(name, "CONNECTED", connection_id=row["connection_id"])
                ready.wait(timeout=8)
                connection.begin()
                order = (1,) if variant == "wait" else ((1, 2) if name == "A" else (2, 1))
                if variant == "wait" and name == "B":
                    wait_for(held, failed)
                    log.emit(name, "UPDATE_REQUESTED", product_id=1)
                    requested.set()
                for index, product_id in enumerate(order):
                    if failed.is_set():
                        raise ConfigError("Worker khác đã lỗi; hủy transaction.")
                    writing = True
                    # The database executes this SQL and holds its own row locks.
                    cursor.execute("UPDATE b2_products SET stock=stock-1 WHERE id=%s AND stock>=1", (product_id,))
                    writing = False
                    if cursor.rowcount != 1:
                        raise ConfigError("Fixture không đủ hàng hoặc sai sản phẩm.")
                    log.emit(name, "UPDATED_NOT_COMMITTED", product_id=product_id, changed_count=cursor.rowcount)
                    if index == 0:
                        if variant == "wait" and name == "A":
                            held.set()
                            wait_for(release, failed, timeout=hold_seconds + 15)
                        elif variant != "wait":
                            first_updates.wait(timeout=8)
                if failed.is_set():
                    raise ConfigError("Worker khác đã lỗi; không commit.")
                writing = True
                connection.commit()
                writing = False
                row.update(status="committed", attempts=[{"status": "committed", "decremented": list(order)}])
                log.emit(name, "COMMITTED")
        except Exception as error:
            details = public_error(error)
            if connection is not None:
                try:
                    connection.rollback()
                except Exception:
                    row["cleanup_error"] = True
            if details["error_code"] == 1213:
                row.update(status="aborted", attempts=[{"status": "rolled_back", "error_code": 1213}])
                log.emit(name, "DEADLOCK_1213_ROLLED_BACK")
            else:
                row.update(status="error", unknown_outcome=writing, **details)
                failed.set()
                ready.abort()
                first_updates.abort()
                held.set()
                requested.set()
                release.set()
                log.emit(name, "ERROR", **details)
        finally:
            if connection is not None:
                try:
                    connection.close()
                except Exception:
                    row["cleanup_error"] = True

    observed = {}
    with ThreadPoolExecutor(max_workers=2, thread_name_prefix="B2-MySQL") as pool:
        futures = [pool.submit(worker, name) for name in rows]
        if variant == "wait":
            try:
                wait_for(requested, failed)
                deadline = time.perf_counter() + 3
                snapshot = []
                while not snapshot and time.perf_counter() < deadline and not failed.is_set():
                    snapshot = diagnostic.lock_waits(rows["B"]["connection_id"], rows["A"]["connection_id"])
                    if not snapshot:
                        time.sleep(0.05)
                if not snapshot:
                    raise ConfigError("Chưa xác nhận được chờ khóa phía server.")
                observed = {"server_wait_observed": True, "lock_waits": snapshot}
                log.emit("MONITOR", "SERVER_LOCK_WAIT_CONFIRMED", **snapshot[0])
                failed.wait(timeout=hold_seconds)
            except Exception as error:
                failed.set()
                observed["coordinator_error"] = public_error(error)
                log.emit("MONITOR", "ERROR", **public_error(error))
            finally:
                release.set()
        for future in futures:
            future.result()
    return list(rows.values()), observed


class DockerDiagnostics:
    def _query(self, sql):
        script = 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -uroot --batch --raw --skip-column-names -e "$1"'
        try:
            result = subprocess.run(
                ["docker", "compose", "exec", "-T", "mysql", "sh", "-c", script, "b2-diagnostics", sql],
                cwd=PROJECT_ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=12, check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            raise ConfigError("Không đọc được diagnostic Docker; kiểm tra Docker Desktop/quyền truy cập.") from None
        if result.returncode:
            raise ConfigError("MySQL diagnostic thất bại; kiểm tra container mysql và credentials root đã khởi tạo.")
        return result.stdout.strip()

    def identity(self):
        return json.loads(self._query("SELECT JSON_OBJECT('server_uuid', @@server_uuid, "
                                     "'version', VERSION(), 'deadlock_detection', @@innodb_deadlock_detect)"))

    def verify_server(self, expected_uuid):
        identity = self.identity()
        if identity["server_uuid"] != expected_uuid:
            raise ConfigError("Server UUID của config và MySQL Compose khác nhau; không chạy/reset B2.")
        if not identity["deadlock_detection"]:
            raise ConfigError("innodb_deadlock_detect đang tắt; cần bật trước demo deadlock.")
        return identity

    def lock_waits(self, waiting_connection, blocking_connection):
        if type(waiting_connection) is not int or type(blocking_connection) is not int:
            raise ConfigError("Connection id diagnostic phải là số nguyên.")
        sql = (
            "SELECT JSON_OBJECT('waiting_connection_id', rt.PROCESSLIST_ID, "
            "'blocking_connection_id', bt.PROCESSLIST_ID, 'database', dl.OBJECT_SCHEMA, "
            "'table', dl.OBJECT_NAME, 'index', dl.INDEX_NAME, 'lock_type', dl.LOCK_TYPE, "
            "'lock_mode', dl.LOCK_MODE, 'lock_data', dl.LOCK_DATA) "
            "FROM performance_schema.data_lock_waits AS w "
            "JOIN performance_schema.threads AS rt ON rt.THREAD_ID=w.REQUESTING_THREAD_ID "
            "JOIN performance_schema.threads AS bt ON bt.THREAD_ID=w.BLOCKING_THREAD_ID "
            "JOIN performance_schema.data_locks AS dl "
            "ON dl.ENGINE=w.ENGINE AND dl.ENGINE_LOCK_ID=w.REQUESTING_ENGINE_LOCK_ID "
            f"WHERE rt.PROCESSLIST_ID={waiting_connection} AND bt.PROCESSLIST_ID={blocking_connection} "
            f"AND dl.OBJECT_SCHEMA='dbms_concurrency' AND dl.OBJECT_NAME='b2_products'"
        )
        return [json.loads(line) for line in self._query(sql).splitlines() if line.strip()]

    def innodb_status(self):
        output = self._query("SHOW ENGINE INNODB STATUS")
        return output.split("\t", 2)[-1]


def deadlock_trace_matches(status, connection_ids):
    if "LATEST DETECTED DEADLOCK" not in status:
        return False
    section = status.split("LATEST DETECTED DEADLOCK", 1)[1].split("\nTRANSACTIONS", 1)[0]
    found = {int(value) for value in re.findall(r"MySQL thread id (\d+)", section)}
    return set(connection_ids).issubset(found) and "WE ROLL BACK TRANSACTION" in section.upper()
