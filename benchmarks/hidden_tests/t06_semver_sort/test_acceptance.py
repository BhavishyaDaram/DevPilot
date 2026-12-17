# DEVPILOT-HIDDEN-CANARY-t06_semver_sort
import unittest
from release.versions import sort_versions


class Acceptance(unittest.TestCase):
    def test_numeric_not_lexicographic(self):
        self.assertEqual(sort_versions(["1.10.0", "1.2.0", "1.9.1"]), ["1.2.0", "1.9.1", "1.10.0"])

    def test_prefix_is_older(self):
        self.assertEqual(sort_versions(["1.2.1", "1.2"]), ["1.2", "1.2.1"])

    def test_invalid(self):
        with self.assertRaises(ValueError):
            sort_versions(["1.x.0", "1.0.0"])
