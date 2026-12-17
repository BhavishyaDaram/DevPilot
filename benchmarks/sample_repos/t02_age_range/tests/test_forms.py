import unittest
from registration.forms import parse_age


class ParseAgeTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(parse_age("30"), 30)

    def test_text_rejected(self):
        with self.assertRaises(ValueError):
            parse_age("abc")
