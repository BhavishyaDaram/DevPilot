import unittest
from release.versions import sort_versions


class SortVersionsTests(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(sort_versions([]), [])

    def test_simple(self):
        self.assertEqual(sort_versions(["2.0.0", "1.0.0"]), ["1.0.0", "2.0.0"])
