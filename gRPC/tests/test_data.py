import json
import os
from pathlib import Path
import tempfile
import unittest

import data


class DataTests(unittest.TestCase):
    def setUp(self):
        self.data = data
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'packing.json'

    def write(self, payload):
        self.path.write_text(json.dumps(payload, ensure_ascii=False), encoding='utf-8')

    def test_normalizes_merges_and_preserves_original_case(self):
        self.write({'categories': [None, {'name': ' Gear  kit ', 'items': [' Camera ', 'Camera', '', None, 'Čepička']}, {'name': 'Gear kit', 'items': ['Camera', 'USB  charger']}, {'name': '', 'items': ['bad']}, {'name': 'bad', 'items': 'text'}]})
        self.assertEqual(self.data.load_packing_data(self.path), {'Gear kit': ['Camera', 'Čepička', 'USB charger']})

    def test_invalid_documents_are_rejected(self):
        for payload in [None, [], {}, {'categories': {}}, {'categories': []}, {'categories': [{'name': 'Empty', 'items': ['', None]}]}]:
            with self.subTest(payload=payload):
                self.write(payload)
                with self.assertRaises(self.data.DataError):
                    self.data.load_packing_data(self.path)

    def test_missing_malformed_and_non_utf8_are_rejected(self):
        with self.assertRaises(self.data.DataError):
            self.data.load_packing_data(self.path)
        for raw in [b'{bad', b'\xff']:
            self.path.write_bytes(raw)
            with self.assertRaises(self.data.DataError):
                self.data.load_packing_data(self.path)

    def test_default_path_independent_of_working_directory(self):
        old = Path.cwd()
        try:
            os.chdir(self.tmp.name)
            categories = self.data.load_packing_data()
        finally:
            os.chdir(old)
        self.assertIn('Other', categories)
        self.assertIn('Batteries', categories['Other'])


if __name__ == '__main__':
    unittest.main()
