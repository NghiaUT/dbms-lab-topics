"""Run sequential integration tests against isolated Docker Compose projects.

Run from source_code: .venv/Scripts/python.exe -X utf8 qa/verify_docker.py
Existing experiment containers must be stopped because the documented ports are used.
Fresh QA volumes are retained, and only the QA containers are stopped on exit.
"""

from collections import Counter
from datetime import datetime, timezone
import csv
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time


ROOT = Path(__file__).resolve().parents[1]
TOPIC = ROOT / "experiments/concurrency_control"
STAMP = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
OUT = ROOT / "qa/runs" / STAMP
OUT.mkdir(parents=True, exist_ok=False)
BASE_PROJECT = "topic5-qa-" + STAMP.lower()
B2_PROJECT = BASE_PROJECT + "-b2"
ENV = {**os.environ, "COMPOSE_PROJECT_NAME": BASE_PROJECT, "PYTHONIOENCODING": "utf-8"}
BASE = ["docker", "compose", "-p", BASE_PROJECT]
B2 = ["docker", "compose", "-p", B2_PROJECT, "-f", "docker-compose.b2.yml"]
CLI = [sys.executable, "-X", "utf8", str(TOPIC / "run.py")]
REPORT = {"started_utc": STAMP, "projects": [BASE_PROJECT, B2_PROJECT], "checks": [], "ok": False}


def persist():
    (OUT / "validation.json").write_text(json.dumps(REPORT, ensure_ascii=False, indent=2), encoding="utf-8")


def run(name, args, *, expected=0, timeout=300, stdin=None):
    print(f"RUN {name}", flush=True)
    started = time.perf_counter()
    result = subprocess.run(args, cwd=ROOT, env=ENV, input=stdin, capture_output=True,
                            text=True, encoding="utf-8", errors="replace", timeout=timeout)
    output = result.stdout + result.stderr
    (OUT / f"{name}.log").write_text(output, encoding="utf-8")
    passed = result.returncode == expected
    REPORT["checks"].append({"name": name, "command": args, "expected_exit": expected,
                             "exit_code": result.returncode, "pass": passed,
                             "duration_s": round(time.perf_counter() - started, 3)})
    persist()
    print(f"{'PASS' if passed else 'FAIL'} {name} ({result.returncode})", flush=True)
    if not passed:
        print(output[-3000:], flush=True)
        raise AssertionError(f"{name}: unexpected exit {result.returncode}")
    return output


def assert_check(name, condition, **details):
    REPORT["checks"].append({"name": name, "pass": bool(condition), **details})
    persist()
    if not condition:
        raise AssertionError(name)
    print(f"PASS {name}", flush=True)


def suite(name, arguments, count):
    output = run(name, CLI + arguments + ["--save"], timeout=900)
    paths = [line[len("Evidence: "):] for line in output.splitlines() if line.startswith("Evidence: ")]
    assert len(paths) == 1, f"Missing evidence for {name}"
    raw_path = Path(paths[0])
    path = raw_path if raw_path.is_absolute() else ROOT / raw_path
    summary = json.loads((path / "summary.json").read_text(encoding="utf-8"))
    trials = summary["trials"]
    assert_check(name + "-evidence", summary["ok"] and len(trials) == count,
                 trials=len(trials), evidence=str(path.relative_to(ROOT)))
    return path, trials


AUTH = 'const a=db.getSiblingDB("admin"); a.auth(process.env.MONGO_INITDB_ROOT_USERNAME,process.env.MONGO_INITDB_ROOT_PASSWORD); const d=db.getSiblingDB("dbms_concurrency"); '


def mongo(name, javascript):
    return run(name, B2 + ["exec", "-T", "mongodb", "mongosh", "--quiet", "--host", "127.0.0.1", "--eval", AUTH + javascript])


def source_hashes():
    return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in TOPIC.rglob("*") if p.is_file() and p.suffix in (".py", ".sql", ".js")}


profile_before = None
generated_local_config = False
try:
    REPORT["source_sha256"] = source_hashes()
    run("docker-version", ["docker", "version"])
    # Never touch running services that already occupy the documented ports.
    running = run("running-before", ["docker", "ps", "--format", "{{json .}}"])
    assert_check("documented-ports-free", not any(f"127.0.0.1:{p}->" in running for p in (3307, 27018, 27019)))
    if not (TOPIC / "config/config.yaml").exists() and not (ROOT / ".env").exists():
        run("init-config", CLI + ["init-config"])
        generated_local_config = True
    assert_check("local-config-present", (TOPIC / "config/config.yaml").exists() and (ROOT / ".env").exists())
    run("compose-base-config", BASE + ["config", "--quiet"])
    run("compose-b2-config", B2 + ["config", "--quiet"])
    run("start-base", BASE + ["up", "-d", "--wait", "--wait-timeout", "240"], timeout=600)
    run("start-b2", B2 + ["up", "-d", "--wait", "--wait-timeout", "240", "mongodb"], timeout=600)
    run("init-replica-set", B2 + ["exec", "-T", "mongodb", "mongosh", "--quiet", "--host", "127.0.0.1", "--file", "/opt/b2/setup-mongodb.js"])
    run("init-replica-set-idempotent", B2 + ["exec", "-T", "mongodb", "mongosh", "--quiet", "--host", "127.0.0.1", "--file", "/opt/b2/setup-mongodb.js"])
    run("baseline-check", CLI + ["check", "--db", "both", "--save"])
    run("setup-idempotent", CLI + ["setup", "--db", "both", "--save"])
    suite("e1-main", ["safe", "--db", "both", "--repetitions", "20", "--quiet"], 40)
    suite("e1-empty-stock", ["safe", "--db", "both", "--initial-stock", "0", "--repetitions", "3", "--quiet"], 6)
    suite("e1-one-worker", ["safe", "--db", "both", "--workers", "1", "--repetitions", "3", "--quiet"], 6)
    before_text = mongo("profiler-before", 'print(JSON.stringify(d.getProfilingStatus()));')
    profile_before = json.loads(before_text.strip().splitlines()[-1])
    mongo("profiler-enable", 'd.setProfilingLevel(2,{filter:{ns:"dbms_concurrency.b2_products"}});')
    since = datetime.now(timezone.utc).isoformat()
    suite("e2-main", ["b2", "--db", "both", "--variant", "all", "--repetitions", "3"], 12)
    suite("e2-retry", ["b2", "--db", "both", "--variant", "retry", "--repetitions", "3"], 6)
    profile_text = mongo("native-mongodb-profiler", 'print(EJSON.stringify(d.system.profile.find({ts:{$gte:new Date(' + json.dumps(since) + ')},ns:"dbms_concurrency.b2_products",errCode:112}).toArray()));')
    native = json.loads(profile_text.strip().splitlines()[-1])
    labels = Counter(row.get("command", {}).get("comment", "") for row in native)
    assert_check("native-mongo-conflict-evidence", all(labels[f"B2:{v}:{w}"] >= 3 for v, w in (("wait", "B"), ("detect", "A"), ("retry", "A"))), counts=dict(labels))
    mongo("profiler-restore", 'd.setProfilingLevel(' + str(profile_before["was"]) + ',' + json.dumps({k: profile_before[k] for k in ("slowms", "sampleRate") if k in profile_before} | {"filter": profile_before.get("filter", "unset")}) + ');')
    profile_before = None
    path, trials = suite("e3-full-matrix", ["benchmark", "--db", "both", "--workload", "both", "--workers", "1", "10", "50", "100", "--total-operations", "1000", "--warmup", "100", "--repetitions", "1"], 16)
    # Recompute integrity and latency independently from CSV, not only application PASS.
    for trial in trials:
        raw_ev = Path(trial["evidence_path"])
        evidence = raw_ev if raw_ev.is_absolute() else ROOT / raw_ev
        with (evidence / "raw/measurements.csv").open(encoding="utf-8", newline="") as stream:
            records = list(csv.DictReader(stream))
        snapshots = json.loads((evidence / "raw/stocks.json").read_text(encoding="utf-8"))
        valid = True
        for phase, expected in (("warmup", 100), ("measured", 1000)):
            rows = [r for r in records if r["phase"] == phase]
            accepted = Counter(r["product_id"] for r in rows if r["status"] == "success")
            latencies = sorted(float(r["latency_ms"]) for r in rows)
            before, after = snapshots[phase + "_before"], snapshots[phase + "_after"]
            valid &= len(rows) == expected and {int(r["request_id"]) for r in rows} == set(range(expected))
            valid &= sum(accepted.values()) == expected and before.keys() == after.keys()
            valid &= all(after[k] >= 0 and before[k] - after[k] == accepted[k] for k in before)
            if phase == "measured":
                valid &= abs(latencies[949] - trial["summary"]["success_p95_ms"]) < 1e-8
        assert_check(f"csv-integrity-{trial['dbms']}-{trial['workload']}-{trial['workers']}", valid)
    for name, arguments in (
        ("reject-zero-workers", ["safe", "--workers", "0"]),
        ("reject-negative-stock", ["safe", "--initial-stock", "-1"]),
        ("reject-hold-too-long", ["b2", "--hold-seconds", "121"]),
        ("reject-pause-benchmark", ["benchmark", "--pause"]),
    ):
        run(name, CLI + arguments, expected=2)
    run("reject-short-benchmark", CLI + ["benchmark", "--workers", "100", "--total-operations", "10"], expected=1)
    run("reject-overwrite-config", CLI + ["init-config"], expected=1)
    run("stop-base-for-restart", BASE + ["stop"])
    run("stop-b2-for-restart", B2 + ["stop"])
    run("restart-base", BASE + ["up", "-d", "--wait", "--wait-timeout", "240"])
    run("restart-b2", B2 + ["up", "-d", "--wait", "--wait-timeout", "240"])
    suite("e1-after-restart", ["safe", "--db", "both", "--quiet"], 2)
    suite("e2-after-restart", ["b2", "--db", "both", "--variant", "all"], 4)
    assert_check("experiment-sources-unchanged", source_hashes() == REPORT["source_sha256"])
    REPORT["ok"] = True
except Exception as error:
    REPORT["error"] = {"type": type(error).__name__, "message": str(error)}
    print(f"FAILED: {error}", flush=True)
finally:
    if profile_before is not None:
        try:
            mongo("profiler-restore-finally", 'd.setProfilingLevel(' + str(profile_before["was"]) + ',' + json.dumps({k: profile_before[k] for k in ("slowms", "sampleRate") if k in profile_before} | {"filter": profile_before.get("filter", "unset")}) + ');')
        except Exception:
            REPORT["ok"] = False
    for name, command in (("final-base-state", BASE + ["ps", "--format", "json"]), ("final-b2-state", B2 + ["ps", "--format", "json"]), ("stop-qa-base", BASE + ["stop"]), ("stop-qa-b2", B2 + ["stop"])):
        try:
            run(name, command)
        except Exception:
            REPORT["ok"] = False
    if generated_local_config:
        # These credentials belong to fresh QA volumes, never to old default projects.
        # Restore the original absence of default credentials after stopping QA.
        archived = {}
        for original, filename in ((ROOT / ".env", "compose.env"), (TOPIC / "config/config.yaml", "config.yaml")):
            target = OUT / filename
            original.rename(target)
            archived[str(original.relative_to(ROOT))] = str(target.relative_to(ROOT))
        REPORT["local_configuration_archived"] = archived
    REPORT["finished_utc"] = datetime.now(timezone.utc).isoformat()
    persist()
    print(f"RESULT: {OUT / 'validation.json'}", flush=True)
sys.exit(0 if REPORT["ok"] else 1)
