import unittest
from datautil.flatten import flatten


class FlattenTests(unittest.TestCase):
    def test_flat(self):
        self.assertEqual(flatten({"a": 1, "b": 2}), {"a": 1, "b": 2})

    def test_one_level(self):
        self.assertEqual(flatten({"a": {"b": 1}}), {"a.b": 1})
