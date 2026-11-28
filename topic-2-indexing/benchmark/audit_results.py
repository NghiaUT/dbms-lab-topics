"""Check saved evidence against the protocol, independently of the runner."""
import json
import statistics
import sys
from pathlib import Path


def audit(folder, full=False, check_reports=True):
    records = json.loads((folder / 'summary.json').read_text())
    seen = set()
    for r in records:
        exp, db, config = r['experiment'], r['dbms'], r['configuration']
        identity = (exp, db, config)
        assert identity not in seen
        seen.add(identity)
        assert r['status'] == 'COMPLETED', identity
        raw = folder / exp.lower() / db / config / 'raw'
        values = r['timings_ms']
        assert len(values) == (5 if exp == 'E5' else 7)
        assert r['median_ms'] == statistics.median(values)
        assert r['min_ms'] == min(values) and r['max_ms'] == max(values)
        assert all(v > 0 for v in values)
        if exp == 'E5':
            for i, value in enumerate(values, 1):
                trial = json.loads((raw / f'trial_{i}.json').read_text())
                assert trial['wall_ms'] == value
                assert trial['record_count'] == 50000 and trial['id_bounds'] == [1,50000]
                assert not trial['import_errors']
                assert trial['batch_size'] == 1000
                indexes = trial['indexes']
                count = len({x['Key_name'] for x in indexes}) if db == 'mysql' else len(indexes)
                assert count == {'baseline':1, 'one_index':2, 'four_indexes':5}[config]
            base = next(x['median_ms'] for x in records if x['dbms'] == db and x['experiment'] == 'E5' and x['configuration'] == 'baseline')
            assert r['write_overhead'] == r['median_ms'] / base
        else:
            assert r['warmup_runs'] == 3
            expected_count = {'E1':1, 'E2':967, 'E3':50, 'E4':10000, 'E7':19981}.get(exp)
            if exp == 'E6':
                expected_count = {'DRAFT':1000, 'DISCONTINUED':4000, 'INACTIVE':15000, 'ACTIVE':80000}[config]
            assert r['result_count'] == expected_count
            indexes = json.loads((raw / 'indexes.json').read_text())
            count = len({x['Key_name'] for x in indexes}) if db == 'mysql' else len(indexes)
            assert count == (1 if config == 'scan' else 2), identity
            expected_fields = {
                ('E1','sku'):['sku'], ('E2','category'):['category'],
                ('E2','category_price'):['category','price'],
                ('E3','sort_first'):['category','created_at','price'],
                ('E3','range_first'):['category','price','created_at'],
                ('E4','noncovering'):['category','price'],
                ('E4','covering'):['category','price','name'],
                ('E7','array_index'):['tags'],
            }.get((exp,config), ['status'] if exp == 'E6' else [])
            if db == 'mysql':
                actual_fields = [i['Column_name'] for i in sorted(indexes, key=lambda x:x['Seq_in_index']) if i['Key_name'] != 'PRIMARY']
                if exp == 'E7' and config == 'array_index':
                    assert any('cast' in str(i.get('Expression')).lower() and 'array' in str(i.get('Expression')).lower() for i in indexes)
                else:
                    assert actual_fields == expected_fields, (identity, actual_fields)
            else:
                actual_fields = [k for i in indexes if i['name'] != '_id_' for k in i['key']]
                assert actual_fields == expected_fields, (identity, actual_fields)
            for i, value in enumerate(values,1):
                run = json.loads((raw / f'measured_{i}.json').read_text())
                assert run['wall_ms'] == value and run['result_count'] == r['result_count']
            if db == 'mysql':
                for name in ('explain.json','explain_format_json.json','explain_analyze.json'):
                    assert json.loads((raw / name).read_text()), identity
            else:
                plan = json.loads((raw / 'explain_executionStats.json').read_text())
                assert plan['executionStats']['nReturned'] == r['result_count']
                assert plan['executionStats']['totalDocsExamined'] == r['docs_examined']
                assert plan['executionStats']['totalKeysExamined'] == r['keys_examined']
                if exp == 'E7' and config == 'array_index':
                    assert '"isMultiKey": true' in json.dumps(plan)
        if check_reports:
            assert (folder / exp.lower() / 'comparison.md').exists()
    if full:
        expected = {f'E{i}':n for i,n in enumerate([4,4,4,4,6,8,4],1)}
        assert len(records) == sum(expected.values())
        for exp, count in expected.items():
            assert sum(r['experiment'] == exp for r in records) == count
    return dict(status='PASS', configurations=len(records), measured_values=sum(len(r['timings_ms']) for r in records), scope='Evidence completeness, raw-summary agreement, medians, counts and index cardinality; mechanism interpretation is reviewed separately.')


if __name__ == '__main__':
    folder = Path(sys.argv[1])
    evidence_only = '--evidence-only' in sys.argv
    result = audit(folder, '--full' in sys.argv, check_reports=not evidence_only)
    if not evidence_only:
        (folder / 'evidence_audit.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))
