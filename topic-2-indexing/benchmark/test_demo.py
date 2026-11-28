"""Check that terminal display never changes query limits or measured-run counts."""
import tempfile
import unittest
from pathlib import Path

from bench import read_case
from demo import row_limit


class LiveContracts(unittest.TestCase):
    def test_display_sample_does_not_limit_mysql_query(self):
        class Engine:
            def __init__(self): self.calls = []
            def indexes(self, engine): return [{'Key_name':'PRIMARY'}]
            def configure(self, engine, keys): pass
            def q(self, sql):
                self.calls.append(sql)
                if sql.startswith('SELECT COUNT'): return [{'n':100000}]
                if sql.startswith('EXPLAIN FORMAT=JSON'): return [{'EXPLAIN':'{"query_block":{}}'}]
                if sql.startswith('EXPLAIN ANALYZE'): return [{'EXPLAIN':'-> Table scan (actual time=1..2 rows=12 loops=1)'}]
                if sql.startswith('EXPLAIN'): return [{'key':None,'type':'ALL','rows':12,'Extra':None}]
                return [{'id':i} for i in range(12)]
        e, output = Engine(), []
        query = 'SELECT * FROM products'
        with tempfile.TemporaryDirectory() as tmp:
            result = read_case(e, Path(tmp), 'E1', 'mysql', 'scan', query, ({},None,None,0), [], lambda k,v:output.append((k,v)), 2)
        self.assertEqual(e.calls.count(query), 10)
        self.assertEqual(result['result_count'], 12)
        self.assertEqual(len(result['timings_ms']), 7)
        sample = next(value for label,value in output if label.startswith('raw rows'))
        self.assertEqual(sample, [{'id':0},{'id':1}])
        self.assertEqual(sum(label.startswith('measured query') for label,_ in output), 7)
        self.assertTrue(any(label == 'EXPLAIN ANALYZE' for label,_ in output))

    def test_rows_option(self):
        self.assertIsNone(row_limit('all'))
        self.assertEqual(row_limit('5'),5)
        from argparse import ArgumentTypeError
        for value in ('-1','bad'):
            with self.assertRaises(ArgumentTypeError): row_limit(value)

    def test_mongo_sample_consumes_full_cursor_without_added_limit(self):
        from types import SimpleNamespace
        calls = []
        def find(filt, projection):
            calls.append((filt, projection))
            # A plain iterator deliberately has no limit() method.
            return iter([{'_id':i} for i in range(12)])
        e = SimpleNamespace(
            indexes=lambda engine:[{'name':'_id_', 'key':{'_id':1}}],
            configure=lambda engine,keys:None,
            mongo=SimpleNamespace(
                products=SimpleNamespace(find=find, count_documents=lambda filt:100000),
                command=lambda *args,**kwargs:{'queryPlanner':{'winningPlan':{'stage':'COLLSCAN'}}, 'executionStats':{'nReturned':12,'totalKeysExamined':0,'totalDocsExamined':100000,'executionTimeMillis':1}}
            )
        )
        output = []
        with tempfile.TemporaryDirectory() as tmp:
            result = read_case(e, Path(tmp), 'E1','mongodb','scan','unused', ({'sku':'test'},None,None,0), [], lambda k,v:output.append((k,v)),2)
        self.assertEqual(calls, [({'sku':'test'},None)]*10)
        self.assertEqual(result['result_count'],12)
        self.assertEqual(len(next(v for k,v in output if k.startswith('raw rows'))),2)


if __name__ == '__main__': unittest.main()
