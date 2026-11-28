"""Independent raw-evidence checks for supplementary runs (no DB writes)."""
import argparse
import hashlib
import json
import random
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(p):
    return json.loads(p.read_text(encoding='utf-8'))


def stage_names(x):
    result = []
    if isinstance(x, dict):
        if 'stage' in x: result.append(x['stage'])
        for v in x.values(): result.extend(stage_names(v))
    elif isinstance(x, list):
        for v in x: result.extend(stage_names(v))
    return result


def percentile(values, fraction):
    s = sorted(values)
    pos = (len(s)-1)*fraction
    i = int(pos)
    return s[i] + (pos-i)*(s[min(i+1,len(s)-1)]-s[i])


def audit(folder, *, published=False):
    assert read(folder/'run_status.json')['status'] == 'PASS'
    design = read(folder/'e5b/design.json')
    blocks = design['blocks']
    assert blocks >= 10 and len(design['orders']) == blocks
    rng = random.Random(design['seed'])
    distinct = set()
    for b, entry in enumerate(design['orders'],1):
        order = ['baseline','one_index','four_indexes']; rng.shuffle(order)
        assert entry == dict(block=b, order=order)
        distinct.add(tuple(order))
    assert len(distinct) > 1
    records = read(folder/'summary.json')
    assert len(records) == 22
    identities = {(r['experiment'],r['dbms'],r['configuration']) for r in records}
    assert len(identities) == 22
    for r in records:
        db = r['dbms']
        if r['experiment'] == 'E5b':
            values = []
            for b in range(1,blocks+1):
                raw = folder/'e5b'/db/f'block_{b:02d}'/r['configuration']
                trial = read(raw/'trial.json')
                assert trial == r['trials'][b-1]
                assert trial['block'] == b
                assert design['orders'][b-1]['order'][trial['order']-1] == r['configuration']
                assert trial['empty_count'] == 0 and not trial['failures']
                assert trial['counts'] == dict(n=50000,lo=1,hi=50000)
                assert trial['batch_size'] == 1000
                indexes = read(raw/'indexes_before_insert.json')
                assert indexes == trial['indexes']
                expected = {'baseline':[], 'one_index':['sku'], 'four_indexes':['sku','category','price','created_at']}[r['configuration']]
                if db == 'mysql':
                    actual = [i['Column_name'] for i in indexes if i['Key_name']!='PRIMARY']
                else:
                    actual = [k for i in indexes if i['name']!='_id_' for k in i['key']]
                assert sorted(actual) == sorted(expected)
                assert trial['storage']
                values.append(trial['wall_ms'])
            base = next(x for x in records if x['experiment']=='E5b' and x['dbms']==db and x['configuration']=='baseline')
            assert r['write_overhead'] == r['median_ms']/base['median_ms']
        else:
            status, mode = r['status_value'], r['mode']
            expected = {'DRAFT':1000,'DISCONTINUED':4000,'INACTIVE':15000,'ACTIVE':80000}[status]
            raw = folder/'e6b'/db/status/mode
            assert r['warmup_runs']==3 and r['measured_runs']==7 and r['result_count']==expected
            for i in range(1,4): assert read(raw/f'warmup_{i}.json')['result_count']==expected
            values=[]
            for i in range(1,8):
                measurement=read(raw/f'measured_{i}.json')
                assert measurement['result_count']==expected
                values.append(measurement['wall_ms'])
            indexes=read(raw/'indexes.json')
            query=read(raw/'query.json')
            if db=='mysql':
                assert {i['Key_name'] for i in indexes}=={'PRIMARY','bench_e6b_status'}
                plan=read(raw/'explain.json')[0]
                tree=read(raw/'explain_analyze.json')[0]['EXPLAIN']
                assert r['metrics']['access_type']==plan['type']
                assert r['metrics']['actual_iterator_output']==read(raw/'explain_analyze.json')
                assert read(raw/'explain_format_json.json')
                if mode=='forced_scan':
                    assert plan['type']=='ALL' and plan['key'] is None
                    assert 'Table scan on products' in tree and 'rows=100000 loops=1' in tree
                    assert 'IGNORE INDEX (bench_e6b_status)' in query['sql']
                else: assert 'IGNORE INDEX' not in query['sql']
            else:
                assert {i['name'] for i in indexes}=={'_id_','bench_e6b_status'}
                plan=read(raw/'explain_executionStats.json')
                stages=stage_names(plan['queryPlanner']['winningPlan'])
                s=plan['executionStats']
                assert s['nReturned']==expected
                assert s['totalDocsExamined']==r['metrics']['docs_examined']
                assert s['totalKeysExamined']==r['metrics']['keys_examined']
                assert s['executionTimeMillis']==r['metrics']['server_ms']
                if mode=='forced_scan':
                    assert 'COLLSCAN' in stages and 'IXSCAN' not in stages
                    assert s['totalDocsExamined']==100000 and s['totalKeysExamined']==0
                    assert query['hint']=={'$natural':1}
                else: assert 'hint' not in query
        assert values==r['timings_ms'] and all(v>0 for v in values)
        assert statistics.median(values)==r['median_ms']
        assert min(values)==r['min_ms'] and max(values)==r['max_ms']
        for field, fraction in [('q1_ms',.25),('q3_ms',.75)]:
            assert abs(r[field]-percentile(values,fraction))<1e-8
        assert abs(r['iqr_ms']-(r['q3_ms']-r['q1_ms']))<1e-8
    for db in ('mysql','mongodb'):
        before=read(folder/'e6b'/db/'indexes_before.json')
        after=read(folder/'e6b'/db/'indexes_restored.json')
        if db=='mysql':
            fields=['Key_name','Column_name','Seq_in_index','Collation','Non_unique']
            normalize=lambda rows: sorted(tuple(str(i.get(f)) for f in fields) for i in rows)
        else:
            normalize=lambda rows: sorted((i['name'],str(i['key'])) for i in rows)
        assert normalize(before)==normalize(after)
    for moment in ('before','after'):
        d=read(folder/f'full_data_digest_{moment}.json')
        assert d['status']=='PASS' and d['canonical']==d['mysql']==d['mongodb']
    preservation = read(folder/'preservation_check.json')
    assert preservation['status'] == 'PASS'
    result = dict(status='PASS', configurations=22, write_trials=blocks*6, read_measurements=112,
                  forced_scans=8, distinct_block_orders=len(distinct),
                  scope='Raw-summary agreement, index definitions, empty targets, randomized order, forced plans, data digests.')
    if published:
        result['historical_preservation_record'] = preservation['files']
    else:
        preserved = read(folder/'preserved_results_sha256.json')
        assert preservation['files'] == len(preserved)
        for name, digest in preserved.items():
            path = (ROOT / name).resolve()
            assert path.is_relative_to(ROOT / 'benchmark/results'), name
            assert hashlib.sha256(path.read_bytes()).hexdigest() == digest, name
        result['preserved_files'] = len(preserved)
        result['scope'] += ' SHA256 of previous local runs.'
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--published', action='store_true', help='Audit the published snapshot without requiring old run files from the original host.')
    args = parser.parse_args()
    result = audit(args.folder, published=args.published)
    if not args.published:
        (args.folder/'supplementary_audit.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result,indent=2))
