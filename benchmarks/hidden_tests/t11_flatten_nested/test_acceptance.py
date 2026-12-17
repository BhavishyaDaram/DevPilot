# DEVPILOT-HIDDEN-CANARY-t11_flatten_nested
import unittest
from datautil.flatten import flatten


class Acceptance(unittest.TestCase):
    def test_deep(self):
        self.assertEqual(flatten({"a": {"b": {"c": 1, "d": 2}}, "e": 3}), {"a.b.c": 1, "a.b.d": 2, "e": 3})

    def test_separator(self):
        self.assertEqual(flatten({"a": {"b": {"c": 1}}}, sep="/"), {"a/b/c": 1})

    def test_lists_untouched_and_empty_dict(self):
        self.assertEqual(flatten({"a": {"b": [1, 2]}, "z": {}}), {"a.b": [1, 2]})
