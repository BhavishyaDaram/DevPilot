import json
import os
import tempfile
import unittest
from config.loader import load_config


class LoadConfigTests(unittest.TestCase):
    def test_merges_file_over_defaults(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "c.json")
            with open(p, "w") as fh:
                json.dump({"port": 9000}, fh)
            self.assertEqual(load_config(p, {"port": 80, "debug": False}), {"port": 9000, "debug": False})
