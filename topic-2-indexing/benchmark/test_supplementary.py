"""Offline failure-path tests; these are not database benchmark observations."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from supplementary import SupplementEngines, check_read_indexes, read_comparison
from audit_supplementary import percentile


class SupplementContracts(unittest.TestCase):
    def test_unowned_write_target_rejected_before_query(self):
        engine=object.__new__(SupplementEngines)
        engine.q=Mock()
        with self.assertRaises(AssertionError): engine.guard('customers')
        engine.q.assert_not_called()

    def test_ineffective_force_scan_aborts_before_measurement(self):
        class Fake:
            def __init__(self): self.executed=[]; self.configurations=[]
            def indexes(self,engine): return [{'Key_name':'PRIMARY'}]
            def configure(self,engine,keys): self.configurations.append((engine,keys))
            def q(self,sql,params=None):
                if sql.startswith('EXPLAIN ANALYZE'):
                    return [{'EXPLAIN':'-> Index lookup on products using bench_e6b_status (actual time=1..2 rows=1000 loops=1)'}]
                if sql.startswith('EXPLAIN'):
                    return [{'type':'ref','key':'bench_e6b_status','rows':1000}]
                if sql.startswith('SELECT *'):
                    self.executed.append(sql); return [None]*1000
                return []
        engine=Fake()
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(AssertionError): read_comparison(engine,Path(tmp))
        self.assertEqual(len(engine.executed),10) # natural warmups + measurements only
        self.assertFalse(any('IGNORE INDEX' in sql for sql in engine.executed))
        self.assertEqual(engine.configurations[-1],('mysql',[])) # restoration attempted

    def test_inclusive_quartiles_known_values(self):
        self.assertEqual(percentile([0,10,20,30],.25),7.5)
        self.assertEqual(percentile([0,10,20,30],.75),22.5)

    def test_e7_index_requires_explicit_prepare(self):
        engine = Mock()
        engine.q.return_value = [{'Tables_in_benchmark_db': 'products'}]
        engine.mongo.list_collection_names.return_value = ['products']
        engine.indexes.side_effect = lambda db: (
            [{'Key_name': 'PRIMARY'}, {'Key_name': 'bench_0', 'Column_name': None}]
            if db == 'mysql' else [{'name': '_id_'}, {'name': 'bench_0'}]
        )
        with self.assertRaisesRegex(RuntimeError, 'Use --prepare'):
            check_read_indexes(engine, prepare=False)
        check_read_indexes(engine, prepare=True)
        engine.configure.assert_not_called()
        engine.reset.assert_not_called()

    def test_prepare_rejects_unowned_read_index(self):
        engine = Mock()
        engine.q.return_value = [{'Tables_in_benchmark_db': 'products'}]
        engine.indexes.return_value = [{'Key_name': 'PRIMARY'}, {'Key_name': 'external_index'}]
        with self.assertRaisesRegex(RuntimeError, 'unowned products index'):
            check_read_indexes(engine, prepare=True)
        engine.reset.assert_not_called()


if __name__=='__main__': unittest.main()
