# DEVPILOT-HIDDEN-CANARY-t02_age_range
import unittest
from registration.forms import parse_age


class Acceptance(unittest.TestCase):
    def test_negative(self):
        with self.assertRaises(ValueError):
            parse_age("-1")

    def test_too_large(self):
        for v in ["121", "500", 1000]:
            with self.assertRaises(ValueError):
                parse_age(v)

    def test_boundaries(self):
        self.assertEqual(parse_age("0"), 0)
        self.assertEqual(parse_age(120), 120)

    def test_whitespace_and_garbage(self):
        self.assertEqual(parse_age(" 42 "), 42)
        for v in ["4.5", "", None]:
            with self.assertRaises(ValueError):
                parse_age(v)
