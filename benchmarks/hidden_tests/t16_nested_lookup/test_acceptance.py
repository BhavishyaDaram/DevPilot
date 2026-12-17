# DEVPILOT-HIDDEN-CANARY-t16_nested_lookup
import unittest
from settings.lookup import get_nested


class Acceptance(unittest.TestCase):
    def test_non_dict_intermediate(self):
        self.assertEqual(get_nested({"a": "text"}, "a.b", "d"), "d")
        self.assertEqual(get_nested({"a": [1, 2]}, "a.b", "d"), "d")
        self.assertEqual(get_nested({"a": None}, "a.b", "d"), "d")

    def test_falsy_values_preserved(self):
        self.assertEqual(get_nested({"a": {"n": 0}}, "a.n", 99), 0)
        self.assertIs(get_nested({"a": {"f": False}}, "a.f", True), False)
        self.assertEqual(get_nested({"a": {"s": ""}}, "a.s", "d"), "")

    def test_missing_deep(self):
        self.assertEqual(get_nested({"a": {}}, "a.b.c", "d"), "d")
