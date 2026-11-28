"""Independent failure-path checks for the canonical input gate."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import verify_dataset


class InputGate(unittest.TestCase):
    def test_manifest_corruption_stops_before_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'products.csv').write_text('corrupt')
            (root / 'SHA256SUMS.txt').write_text('0' * 64 + '  products.csv\n')
            with patch.object(verify_dataset, 'ROOT', root):
                with self.assertRaisesRegex(AssertionError, 'Checksum contradiction'):
                    verify_dataset.verify()

    def test_manifest_path_escape_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'SHA256SUMS.txt').write_text('0' * 64 + '  ../outside.csv\n')
            with patch.object(verify_dataset, 'ROOT', root):
                with self.assertRaisesRegex(AssertionError, 'escapes workspace'):
                    verify_dataset.verify()

    def test_logical_field_mismatch_is_rejected(self):
        source = verify_dataset.ROOT
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with (source / 'products.csv').open() as f:
                (root / 'products.csv').write_text(next(f) + next(f))
            with (source / 'products.ndjson').open() as f:
                doc = json.loads(next(f))
            doc['sku'] = 'wrong'
            (root / 'products.ndjson').write_text(json.dumps(doc) + '\n')
            with patch.object(verify_dataset, 'ROOT', root):
                with self.assertRaises(AssertionError):
                    verify_dataset.verify()


if __name__ == '__main__':
    unittest.main()
