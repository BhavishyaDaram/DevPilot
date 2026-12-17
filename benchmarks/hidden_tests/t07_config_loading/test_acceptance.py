# DEVPILOT-HIDDEN-CANARY-t07_config_loading
import os
import tempfile
import unittest
from config.loader import ConfigError, load_config


class Acceptance(unittest.TestCase):
    def test_missing_file_returns_copy_of_defaults(self):
        defaults = {"a": 1}
        out = load_config("/nonexistent/devpilot-config.json", defaults)
        self.assertEqual(out, {"a": 1})
        self.assertIsNot(out, defaults)

    def test_malformed_json(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "bad.json")
            with open(p, "w") as fh:
                fh.write("{not json")
            with self.assertRaises(ConfigError) as cm:
                load_config(p, {})
            self.assertIn(p, str(cm.exception))

    def test_defaults_not_mutated(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "c.json")
            with open(p, "w") as fh:
                fh.write('{"b": 2}')
            defaults = {"a": 1}
            self.assertEqual(load_config(p, defaults), {"a": 1, "b": 2})
            self.assertEqual(defaults, {"a": 1})
