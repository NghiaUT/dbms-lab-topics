"""Live terminal presentation using the same queries and measurement protocol."""
import argparse
import json
import sys
import traceback
from datetime import datetime, timezone

from bench import Engines, new_run, run_experiment, save, verify


class Terminal:
    def __init__(self, step=False):
        self.step = step

    def __call__(self, label, value):
        print('\n' + '=' * 72, flush=True)
        print(label, flush=True)
        print(value if isinstance(value, str) else json.dumps(value, indent=2, ensure_ascii=False, default=str), flush=True)
        if label == 'configuration' and self.step:
            input('\nPress Enter to configure indexes and execute this case live... ')


def row_limit(value):
    if value.lower() == 'all':
        return None
    try:
        n = int(value)
        if n < 0: raise ValueError
        return n
    except ValueError:
        raise argparse.ArgumentTypeError('--rows must be a nonnegative integer or all')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('experiment', type=int, choices=range(1,8))
    parser.add_argument('--db', choices=['both','mysql','mongodb'], default='both')
    parser.add_argument('--step', action='store_true', help='Pause before each index configuration')
    parser.add_argument('--rows', type=row_limit, default=5, help='Actual rows to display from first measured execution; default 5, or all. Never changes the query.')
    a = parser.parse_args()
    if a.step and not sys.stdin.isatty():
        parser.error('--step requires an interactive terminal')
    terminal = Terminal(a.step)
    e = None
    folder = None
    try:
        print(f'LIVE E{a.experiment} | {datetime.now(timezone.utc).isoformat()}', flush=True)
        print('Connecting to localhost MySQL:13306 and MongoDB:27018...', flush=True)
        e = Engines()
        print('Checking canonical inputs and loaded data...', flush=True)
        inputs = verify()
        loaded = e.verify_loaded()
        folder = new_run()
        save(folder / 'dataset_verification.json', inputs)
        save(folder / 'loaded_verification.json', loaded)
        versions = dict(mysql=e.q('SELECT VERSION() AS version'), mongodb=e.client.server_info()['version'])
        save(folder / 'demo_context.json', dict(mode='live terminal', versions=versions, rows_displayed=a.rows, engines=a.db, source='Current live queries; no prior result files read', note='Console printing is outside timing; row sampling/collection is inside client wall time.'))
        terminal('LIVE server versions', versions)
        print(f'Raw evidence also saved to: {folder}', flush=True)
        print('Plans are printed in full. Row display is a sample unless --rows all; all rows are consumed.', flush=True)
        engines = ('mysql','mongodb') if a.db == 'both' else (a.db,)
        records = run_experiment(e, folder, a.experiment, terminal, a.rows, engines)
        blocked = any(r['status'] == 'BLOCKED' for r in records)
        save(folder / 'run_status.json', dict(status='BLOCKED' if blocked else 'PASS', action='demo', experiment=a.experiment))
        print('\nLive execution finished. No report generation requested.', flush=True)
    except (Exception, KeyboardInterrupt) as ex:
        if folder:
            save(folder / 'run_status.json', dict(status='FAILED', action='demo', error=str(ex), traceback=traceback.format_exc()))
        print(f'\nDemo stopped: {ex}\nIf services are stopped, run .\\benchmark\\demo.ps1 up. If data is missing, run .\\benchmark\\demo.ps1 reset.', file=sys.stderr)
        return 1
    finally:
        if e: e.close()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
