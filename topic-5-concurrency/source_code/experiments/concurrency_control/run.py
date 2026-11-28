"""Shared CLI: safe (B1), b2, benchmark (B3), and environment commands."""

import argparse
import sys

from common.config import ConfigError, init_local_config, load_config
from common.database import products_for, reset_products, read_products, runtime_info, setup
from common.output import DemoEvidence, public_error


def main(argv=None):
    parser = argparse.ArgumentParser(description="Concurrency Control — B1 safe, B2 transactions, B3 benchmark")
    parser.add_argument("action", choices=("init-config", "check", "setup", "reset", "safe", "b2", "benchmark"))
    parser.add_argument("--db", choices=("mysql", "mongodb", "both"), default="both")
    parser.add_argument("--config", default="config/config.yaml")
    parser.add_argument("--repetitions", type=int, default=1)
    parser.add_argument("--save", action="store_true")
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--pause", action="store_true", help="B1/B2: dừng trước/sau mỗi lượt để chụp dữ liệu")
    parser.add_argument("--workers", type=int, nargs="+")
    parser.add_argument("--initial-stock", type=int)
    parser.add_argument("--scenario", choices=("safe", "b2", "benchmark-hotspot", "benchmark-distributed"), default="safe")
    parser.add_argument("--variant", choices=("wait", "detect", "retry", "all"), help="B2: all gồm wait và detect")
    parser.add_argument("--hold-seconds", type=float, help="B2 MySQL wait: giữ khóa 0.1–120 giây để quan sát, mặc định 1")
    parser.add_argument("--workload", choices=("hotspot", "distributed", "both"))
    parser.add_argument("--total-operations", type=int)
    parser.add_argument("--warmup", type=int)
    args = parser.parse_args(argv)
    if args.repetitions < 1:
        parser.error("Số lượt phải dương.")
    if args.workers and any(n < 1 for n in args.workers):
        parser.error("Số worker phải dương.")
    if args.action == "safe" and (len(args.workers or [2]) != 1 or (args.workers or [2])[0] not in (1, 2)):
        parser.error("B1 dùng --workers 1 hoặc 2.")
    if args.action == "b2" and args.workers not in (None, [2]):
        parser.error("B2 dùng đúng hai worker.")
    if args.initial_stock is not None:
        allowed = args.action == "safe" or args.action == "reset" and args.scenario == "safe"
        limit = 1 if args.action == "safe" else 2147483647
        if not allowed or not 0 <= args.initial_stock <= limit:
            parser.error("--initial-stock chỉ dùng cho safe/reset safe; B1 nhận stock 0/1.")
    if (args.variant is not None or args.hold_seconds is not None) and args.action != "b2":
        parser.error("--variant/--hold-seconds chỉ dành cho B2.")
    if args.hold_seconds is not None and not 0.1 <= args.hold_seconds <= 120:
        parser.error("--hold-seconds nhận 0.1–120 giây.")
    if args.pause and args.action not in ("safe", "b2"):
        parser.error("--pause chỉ dành cho B1/B2.")
    if args.action != "benchmark" and (args.workload is not None or args.warmup is not None):
        parser.error("--workload/--warmup chỉ dành cho benchmark.")
    if args.total_operations is not None and args.action not in ("benchmark", "reset"):
        parser.error("--total-operations chỉ dành cho benchmark/reset.")
    if args.action == "init-config":
        if args.config != "config/config.yaml":
            parser.error("init-config chỉ tạo cấu hình mặc định.")
        try:
            print(f"Đã tạo cấu hình: {init_local_config()}")
            return 0
        except (ConfigError, OSError) as error:
            print(str(error) if isinstance(error, ConfigError) else "Không ghi được cấu hình.", file=sys.stderr)
            return 1
    try:
        config = load_config(args.config)
        selected = ("mysql", "mongodb") if args.db == "both" else (args.db,)
        if args.action == "safe":
            import b1
            report = b1.run_suite(config, selected, (args.workers or [2])[0],
                                  1 if args.initial_stock is None else args.initial_stock, args.repetitions,
                                  save=args.save, quiet=args.quiet, pause=args.pause)
        elif args.action == "b2":
            import b2
            report = b2.run_suite(config, selected, args.variant or "all", args.repetitions,
                                  save=args.save, quiet=args.quiet, pause=args.pause, hold_seconds=args.hold_seconds or 1)
        elif args.action == "benchmark":
            import b3
            workloads = ("hotspot", "distributed") if args.workload in (None, "both") else (args.workload,)
            report = b3.run_suite(config, selected, args.workers or [10], workloads,
                                  1000 if args.total_operations is None else args.total_operations,
                                  100 if args.warmup is None else args.warmup, args.repetitions, save=args.save)
        else:
            report = {"ok": True, "databases": {}}
            is_b2 = args.action == "reset" and args.scenario == "b2"
            table = "b2_products" if is_b2 else "products"
            for dbms in selected:
                if args.action == "setup":
                    setup(config, dbms)
                if args.action == "reset":
                    fixture = products_for(args.scenario, total_operations=args.total_operations or config["experiment"]["total_operations"],
                                           initial_stock=1 if args.initial_stock is None else args.initial_stock)
                    reset_products(config, dbms, fixture, table=table, b2=is_b2)
                data = read_products(config, dbms, table=table, b2=is_b2)
                if args.action == "reset" and data != fixture:
                    raise ConfigError("Dữ liệu reset đọc lại không khớp.")
                info = runtime_info(config, dbms, b2=is_b2)
                report["databases"][dbms] = {"products": data, **info}
                print(f"PASS {dbms}: version={info['version']}, database={config[dbms]['database']}, table={table}, rows={len(data)}")
                for row in data[:5]:
                    print(f"  id={row['id']}, name={row['name']}, stock={row['stock']}")
            if len(selected) == 2:
                report["same_products"] = report["databases"]["mysql"]["products"] == report["databases"]["mongodb"]["products"]
                report["ok"] = report["same_products"]
            if args.save:
                evidence = DemoEvidence(config, args.action, "-".join(selected), enabled=True, stage="setup")
                evidence.save_json("summary.json", report)
                print(f"Evidence: {evidence.display_path}")
        return 0 if report["ok"] else 1
    except Exception as error:
        print(str(error) if isinstance(error, ConfigError) else f"ERROR: {public_error(error)}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
