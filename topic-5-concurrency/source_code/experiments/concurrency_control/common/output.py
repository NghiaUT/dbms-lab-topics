"""Lưu log đọc được, JSON chi tiết và CSV tổng kết."""

import csv
from datetime import datetime
from importlib.metadata import version
import json
from pathlib import Path
import sys
import threading
import time
from uuid import uuid4
from zoneinfo import ZoneInfo

from common.config import PROJECT_ROOT, TOPIC_ROOT


def public_error(error):
    """Keep error type/code, never a driver message containing credentials."""
    code = getattr(error, "code", None)
    if not isinstance(code, int) and error.args and type(error.args[0]) is int:
        code = error.args[0]
    return {"error_type": type(error).__name__, "error_code": code if type(code) is int else None}


def write_csv(path, rows):
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


class EventLog:
    def __init__(self, *, verbose=False):
        self.started = time.perf_counter()
        self.events = []
        self.verbose = verbose
        self.lock = threading.Lock()

    def emit(self, worker_id, event, **values):
        with self.lock:
            row = {"elapsed_ms": round((time.perf_counter() - self.started) * 1000, 3),
                   "worker_id": worker_id, "event": event, **values}
            self.events.append(row)
            if self.verbose:
                print(format_event(row), flush=True)


def format_event(row):
    details = ", ".join(f"{key}={value}" for key, value in row.items()
                        if key not in ("elapsed_ms", "worker_id", "event"))
    return f"[+{row['elapsed_ms']:09.3f} ms] [{row['worker_id']}] {row['event']} {details}".rstrip()


class DemoEvidence:
    def __init__(self, config, variant, selection, *, enabled, stage="G3"):
        self.path = None
        if enabled:
            base = Path(config["experiment"]["output_directory"])
            if not base.is_absolute():
                base = TOPIC_ROOT / base
            stamp = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).strftime("%Y%m%dT%H%M%S%f")
            self.path = base / f"{stamp}-{stage.lower()}-{variant}-{selection}-{uuid4().hex[:6]}"
            self.path.mkdir(parents=True, exist_ok=False)
            for directory in ("raw", "tables", "screenshots"):
                (self.path / directory).mkdir()

    @property
    def display_path(self):
        if not self.path:
            return None
        try:
            return self.path.relative_to(PROJECT_ROOT).as_posix()
        except ValueError:
            return self.path.name

    def save_json(self, name, data):
        if self.path:
            (self.path / name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def save_trial(self, trial, events):
        if not self.path:
            return
        context = {key: trial[key] for key in ("dbms", "variant", "repetition")}
        with (self.path / "raw/events.log").open("a", encoding="utf-8") as text_stream:
            text_stream.write(f"\n=== {trial['dbms']} {trial['variant']} repetition={trial['repetition']} ===\n")
            for event in events:
                text_stream.write(format_event(event) + "\n")
            text_stream.write(f"SUMMARY {json.dumps(trial['summary'], ensure_ascii=False)}\n")
        with (self.path / "raw/trials.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(trial, ensure_ascii=False) + "\n")
        target = self.path / "tables/trials.csv"
        row = {**context, **trial["summary"]}
        exists = target.exists()
        with target.open("a", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(row))
            if not exists:
                writer.writeheader()
            writer.writerow(row)


def demo_metadata(config, variant, selected, workers, initial_stock, repetitions):
    return {"implementation": "simple", "variant": variant, "dbms": list(selected), "workers": workers,
            "initial_stock": initial_stock, "repetitions": repetitions,
            "timestamp": datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).isoformat(),
            "python_version": sys.version.split()[0],
            "driver_versions": {name: version(name) for name in ("PyMySQL", "pymongo")},
            "databases": {name: config[name]["database"] for name in selected},
            "runtime": {}, "seed": config["experiment"]["seed"],
            "application_retry_count": 0, "engine_retries": "not_observed"}
