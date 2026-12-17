import unittest
from settings.lookup import get_nested


class GetNestedTests(unittest.TestCase):
    def test_found(self):
        self.assertEqual(get_nested({"a": {"b": 5}}, "a.b"), 5)

    def test_missing_returns_default(self):
        self.assertEqual(get_nested({"a": 1}, "x", "d"), "d")
