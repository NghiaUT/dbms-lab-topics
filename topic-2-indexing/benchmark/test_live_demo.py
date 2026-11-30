"""Contract checks for the presentation path, independent of live rehearsals."""
import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import Mock, call, patch

import bench
import live_demo as live
from read_specs import EXPECTED_ROWS, READ_SPECS


def mysql_tree(rows, child=''):
    return [{'EXPLAIN': f'-> Filter: x (actual time=0.1..1 rows={rows} loops=1)\n{child}'}]


def mongo_plan(stage, returned=1, docs=1, keys=1):
    return {'queryPlanner': {'winningPlan': stage, 'rejectedPlans': [{'stage': 'SORT'}]},
            'executionStats': {'nReturned': returned, 'totalDocsExamined': docs, 'totalKeysExamined': keys},
            'raw_only': 'RAW PLAN MARKER'}


class PresentationContracts(unittest.TestCase):
    def test_query_and_count_contract(self):
        self.assertEqual(EXPECTED_ROWS, {1: 1, 2: 967, 3: 50, 4: 10000, 7: 19981})
        sqls = {
            1: "SELECT * FROM products WHERE sku = 'SKU-0054321'",
            2: "SELECT * FROM products WHERE category = 'Electronics' AND price BETWEEN 100.00 AND 200.00",
            3: "SELECT * FROM products WHERE category = 'Electronics' AND price BETWEEN 100.00 AND 900.00 ORDER BY created_at DESC LIMIT 50",
            4: "SELECT name, price FROM products WHERE category = 'Books'",
            7: "SELECT * FROM products WHERE 'gaming' MEMBER OF(tags)",
        }
        queries = {
            1: {'filter': {'sku': 'SKU-0054321'}},
            2: {'filter': {'category': 'Electronics', 'price': {'$gte': 100, '$lte': 200}}},
            3: {'filter': {'category': 'Electronics', 'price': {'$gte': 100, '$lte': 900}}, 'sort': {'created_at': -1}, 'limit': 50},
            4: {'filter': {'category': 'Books'}, 'projection': {'_id': 0, 'name': 1, 'price': 1}},
            7: {'filter': {'tags': 'gaming'}},
        }
        for number, sql in sqls.items():
            self.assertEqual(READ_SPECS[number][0], sql)
            self.assertEqual(live.mongo_query(READ_SPECS[number][1]), {'find': 'products', **queries[number]})
        self.assertEqual(live.PRESETS, {'core': (1, 3, 4, 7), 'tight': (1, 4, 7)})

    def test_exactly_one_executing_plan_per_state_and_raw_is_opt_in(self):
        def run(raw):
            e = Mock()
            e.q.side_effect = lambda sql: mysql_tree(1) if sql.startswith('EXPLAIN ANALYZE ') else [{'type': 'ALL', 'Extra': 'RAW PLAN MARKER'}]
            e.mongo.command.return_value = mongo_plan({'stage': 'COLLSCAN'}, docs=100000, keys=0)
            e.indexes.side_effect = [
                [{'Key_name': 'PRIMARY', 'Seq_in_index': 1, 'Column_name': 'id', 'Collation': 'A', 'Expression': None}],
                [{'Key_name': 'PRIMARY', 'Seq_in_index': 1, 'Column_name': 'id', 'Collation': 'A', 'Expression': None},
                 {'Key_name': 'bench_0', 'Seq_in_index': 1, 'Column_name': 'sku', 'Collation': 'A', 'Expression': None}],
                [{'name': '_id_', 'key': {'_id': 1}}],
                [{'name': '_id_', 'key': {'_id': 1}}, {'name': 'bench_0', 'key': {'sku': 1}}],
            ]
            with patch.object(bench, 'read_case', side_effect=AssertionError('benchmark path')), patch.object(bench, 'run_experiment', side_effect=AssertionError('benchmark path')), redirect_stdout(io.StringIO()) as out:
                live.present(e, 1, live.ENGINES, raw=raw)
            return e, out.getvalue()

        compact, output = run(False)
        raw, raw_output = run(True)
        sql = "SELECT * FROM products WHERE sku = 'SKU-0054321'"
        self.assertEqual([call.args for call in compact.q.call_args_list], [('EXPLAIN ' + sql,), ('EXPLAIN ANALYZE ' + sql,)] * 2)
        self.assertEqual(compact.mongo.command.call_count, 2)
        self.assertEqual(compact.configure.call_count, 4)
        self.assertEqual(compact.indexes.call_args_list, [call('mysql'), call('mysql'), call('mongodb'), call('mongodb')])
        self.assertEqual(compact.q.call_args_list, raw.q.call_args_list)
        self.assertEqual(compact.mongo.command.call_args_list, raw.mongo.command.call_args_list)
        self.assertNotIn('RAW PLAN MARKER', output)
        self.assertNotIn('queryPlanner', output)
        self.assertNotIn('Điểm cần nói', output)
        self.assertNotIn('Demo elapsed', output)
        self.assertNotIn('Thời gian plan', output)
        self.assertNotIn('Hai cấu hình cùng trả', output)
        self.assertLessEqual(len(output.splitlines()), 23)
        self.assertIn('E1 | Tìm một SKU', output)
        self.assertIn('DB index state: none', output)
        self.assertIn('DB index state: bench_0(sku)', output)
        self.assertIn('Thời gian thực thi DBMS (1 lượt, EXPLAIN ANALYZE): A 1 ms → B 1 ms', output)
        self.assertIn('Thời gian thực thi DBMS (1 lượt, executionStats.executionTimeMillis):', output)
        self.assertIn('không dùng index', output)
        self.assertIn('RAW PLAN MARKER', raw_output)
        self.assertIn('queryPlanner', raw_output)

    def test_mysql_covering_is_not_icp(self):
        for extra, covering in [('Using index condition', False), ('Using where; Using index', True)]:
            observed = live.mysql_observation([{'type': 'ref', 'Extra': extra}], mysql_tree(10000))
            self.assertEqual(observed['covering'], covering)
            self.assertEqual(observed['returned'], 10000)

    def test_mysql_reports_sort_child_not_sort_output(self):
        tree = mysql_tree(50, '    -> Sort: products.created_at DESC (actual time=2..2 rows=50 loops=1)\n'
                              '        -> Index range scan (actual time=0.1..1 rows=7997 loops=1)')
        observed = live.mysql_observation([{'type': 'range', 'Extra': 'Using filesort'}], tree)
        self.assertTrue(observed['sort'])
        self.assertEqual((observed['returned'], observed['sort_input']), (50, 7997))
        self.assertEqual(observed['plan_ms'], 1)
        self.assertIsNone(live.iterator_rows('-> Lookup (actual time=1..2 rows=2 loops=3)'))

    def test_mongo_nested_winner_fetch_sort_and_multikey(self):
        stages = {'queryPlan': {'stage': 'LIMIT', 'inputStage': {'stage': 'SORT', 'inputStages': [
            {'stage': 'FETCH', 'inputStage': {'stage': 'IXSCAN', 'indexName': 'bench_0', 'isMultiKey': True}}]}}}
        obs = live.mongo_observation(mongo_plan(stages))
        self.assertEqual((obs['path'], obs['key']), ('IXSCAN', 'bench_0'))
        self.assertTrue(obs['fetch'] and obs['sort'] and obs['multikey'])
        self.assertFalse(obs['covering'])
        self.assertIn('isMultiKey=true', live.compact(7, 'mongodb', obs))

    def test_mongo_coverage_requires_no_fetch_and_zero_docs(self):
        node = {'stage': 'PROJECTION_COVERED', 'inputStage': {'stage': 'IXSCAN'}}
        self.assertTrue(live.mongo_observation(mongo_plan(node, docs=0))['covering'])
        self.assertFalse(live.mongo_observation(mongo_plan(node, docs=1))['covering'])
        node['inputStage'] = {'stage': 'FETCH', 'inputStage': {'stage': 'IXSCAN'}}
        self.assertFalse(live.mongo_observation(mongo_plan(node, docs=0))['covering'])
        self.assertFalse(live.mongo_observation(mongo_plan(node))['sort'])  # rejected plan only

    def test_e7_mysql_session_collation_and_mvi(self):
        e = Mock()
        e.q.side_effect = lambda sql: mysql_tree(19981) if sql.startswith('EXPLAIN ANALYZE ') else [{'type': 'ref'}]
        e.indexes.side_effect = [
            [{'Key_name': 'PRIMARY', 'Seq_in_index': 1, 'Column_name': 'id', 'Collation': 'A', 'Expression': None}],
            [{'Key_name': 'PRIMARY', 'Seq_in_index': 1, 'Column_name': 'id', 'Collation': 'A', 'Expression': None},
             {'Key_name': 'bench_0', 'Seq_in_index': 1, 'Column_name': None, 'Collation': 'A',
              'Expression': "cast(`tags` as char(32) array)"}],
        ]
        with redirect_stdout(io.StringIO()) as out:
            live.present(e, 7, ('mysql',))
        self.assertEqual(e.q.call_args_list[0].args, ('SET NAMES utf8mb4 COLLATE utf8mb4_0900_bin',))
        self.assertEqual(e.configure.call_args_list[1].args, ('mysql', ['(CAST(tags AS CHAR(32) ARRAY))']))
        self.assertIn('DB index state: none', out.getvalue())
        self.assertIn('DB index state: bench_0(cast(`tags` as char(32) array))', out.getvalue())

    def test_mismatch_stops_before_next_state(self):
        e = Mock()
        e.indexes.return_value = [{'name': '_id_', 'key': {'_id': 1}}]
        e.mongo.command.return_value = mongo_plan({'stage': 'COLLSCAN'}, returned=2)
        with redirect_stdout(io.StringIO()), self.assertRaisesRegex(RuntimeError, 'expected 1'):
            live.present(e, 1, ('mongodb',))
        e.configure.assert_called_once()
        e.indexes.assert_called_once_with('mongodb')

    def test_preflight_rejects_unowned_index_without_mutation(self):
        e = Mock()
        e.indexes.return_value = [{'Key_name': 'PRIMARY'}, {'Key_name': 'bench_0'}, {'Key_name': 'user_idx'}]
        with self.assertRaisesRegex(RuntimeError, 'user_idx'):
            live.assert_owned(e, 'mysql')
        e.configure.assert_not_called()

    def test_core_checks_once_and_never_resets(self):
        e = Mock()
        with patch.object(live, 'Engines', return_value=e), patch.object(live, 'sanity', return_value=(100000, 100000)) as sanity, patch.object(live, 'assert_owned'), patch.object(live, 'present') as present, patch.object(live, 'up') as up, redirect_stdout(io.StringIO()) as out:
            self.assertEqual(live.main(['core']), 0)
        sanity.assert_called_once_with(e)
        self.assertEqual([c.args[1] for c in present.call_args_list], [1, 3, 4, 7])
        self.assertNotIn('Demo elapsed', out.getvalue())
        e.reset.assert_not_called()
        up.assert_not_called()

    def test_prepare_explicitly_starts_and_resets_benchmark(self):
        e = Mock()
        e.q.side_effect = [[], [{'version': '8.4.13'}]]
        e.mongo.list_collection_names.return_value = []
        e.client.server_info.return_value = {'version': '8.0.34'}
        with patch.object(live, 'Engines', return_value=e), patch.object(live, 'sanity', return_value=(100000, 100000)), patch.object(live, 'up') as up, redirect_stdout(io.StringIO()) as out:
            self.assertEqual(live.main(['prepare']), 0)
        up.assert_called_once()
        e.reset.assert_called_once()
        self.assertNotIn('Demo elapsed', out.getvalue())

    def test_index_state_mysql_formatting(self):
        primary = {'Key_name': 'PRIMARY', 'Seq_in_index': 1, 'Column_name': 'id', 'Collation': 'A', 'Expression': None}
        self.assertEqual(live.format_index_state('mysql', [primary]), 'none')
        self.assertEqual(
            live.format_index_state('mysql', [primary, {'Key_name': 'bench_0', 'Seq_in_index': 1, 'Column_name': 'sku', 'Collation': 'A', 'Expression': None}]),
            'bench_0(sku)',
        )
        self.assertEqual(
            live.format_index_state('mysql', [
                primary,
                {'Key_name': 'bench_0', 'Seq_in_index': 3, 'Column_name': 'price', 'Collation': 'A', 'Expression': None},
                {'Key_name': 'bench_0', 'Seq_in_index': 1, 'Column_name': 'category', 'Collation': 'A', 'Expression': None},
                {'Key_name': 'bench_0', 'Seq_in_index': 2, 'Column_name': 'created_at', 'Collation': 'D', 'Expression': None},
            ]),
            'bench_0(category, created_at DESC, price)',
        )
        self.assertEqual(
            live.format_index_state('mysql', [primary, {'Key_name': 'bench_0', 'Seq_in_index': 1, 'Column_name': None, 'Collation': 'A', 'Expression': 'CAST(tags AS CHAR(32) ARRAY)'}]),
            'bench_0(CAST(tags AS CHAR(32) ARRAY))',
        )
        self.assertEqual(
            live.format_index_state('mysql', [primary, {'Key_name': 'bench_0', 'Seq_in_index': 1, 'Column_name': None, 'Collation': 'A', 'Expression': 'cast(`tags` as char(32) array)'}]),
            'bench_0(cast(`tags` as char(32) array))',
        )

    def test_index_state_mongodb_formatting(self):
        id_idx = {'name': '_id_', 'key': {'_id': 1}}
        self.assertEqual(live.format_index_state('mongodb', [id_idx]), 'none')
        self.assertEqual(live.format_index_state('mongodb', [id_idx, {'name': 'bench_0', 'key': {'sku': 1}}]), 'bench_0(sku)')
        self.assertEqual(
            live.format_index_state('mongodb', [id_idx, {'name': 'bench_0', 'key': {'category': 1, 'created_at': -1, 'price': 1}}]),
            'bench_0(category, created_at DESC, price)',
        )

    def test_present_reads_observed_index_state_after_each_configure(self):
        events = []

        class RecordingEngines:
            def configure(self, engine, keys):
                events.append(('configure', engine, keys))

            def indexes(self, engine):
                events.append(('indexes', engine))
                if engine == 'mysql':
                    return [{'Key_name': 'PRIMARY', 'Seq_in_index': 1, 'Column_name': 'id', 'Collation': 'A', 'Expression': None},
                            {'Key_name': 'bench_0', 'Seq_in_index': 1, 'Column_name': 'observed_col', 'Collation': 'A', 'Expression': None}]
                return [{'name': '_id_', 'key': {'_id': 1}}, {'name': 'bench_0', 'key': {'observed_col': 1}}]

            def q(self, sql):
                events.append(('q', sql.split()[0]))
                return mysql_tree(1) if sql.startswith('EXPLAIN ANALYZE ') else [{'type': 'ref', 'key': 'bench_0'}]

            class mongo:
                @staticmethod
                def command(*args, **kwargs):
                    events.append(('mongo', args[0]))
                    return mongo_plan({'stage': 'IXSCAN', 'indexName': 'bench_0'}, docs=1, keys=1)

        with redirect_stdout(io.StringIO()) as out:
            live.present(RecordingEngines(), 1, live.ENGINES)

        self.assertEqual(out.getvalue().count('DB index state: bench_0(observed_col)'), 4)
        self.assertEqual(events, [
            ('configure', 'mysql', []), ('indexes', 'mysql'), ('q', 'EXPLAIN'), ('q', 'EXPLAIN'),
            ('configure', 'mysql', ['sku']), ('indexes', 'mysql'), ('q', 'EXPLAIN'), ('q', 'EXPLAIN'),
            ('configure', 'mongodb', []), ('indexes', 'mongodb'), ('mongo', 'explain'),
            ('configure', 'mongodb', [[('sku', 1)]]), ('indexes', 'mongodb'), ('mongo', 'explain'),
        ])

    def test_interrupted_ddl_next_run_reconstructs_owned_indexes(self):
        e = object.__new__(bench.Engines)
        e.guard = Mock()
        names = {'PRIMARY', 'bench_old'}
        e.indexes = lambda *_: [{'Key_name': name} for name in names]
        def query(sql):
            if ' DROP INDEX ' in sql:
                names.remove(sql.split('`')[1])
            elif sql.startswith('CREATE INDEX'):
                names.add(sql.split()[2])
                if 'bench_old' not in names and interrupt[0]:
                    interrupt[0] = False
                    raise KeyboardInterrupt  # DDL succeeded, client stopped
            elif sql.startswith('EXPLAIN ANALYZE '):
                return mysql_tree(1)
            elif sql.startswith('EXPLAIN '):
                return [{'type': 'ref'}]
        interrupt = [True]
        e.q = query
        with redirect_stdout(io.StringIO()), self.assertRaises(KeyboardInterrupt):
            live.present(e, 1, ('mysql',))
        self.assertEqual(names, {'PRIMARY', 'bench_0'})
        with redirect_stdout(io.StringIO()):
            live.present(e, 1, ('mysql',))
        self.assertEqual(names, {'PRIMARY', 'bench_0'})


if __name__ == '__main__':
    unittest.main()
