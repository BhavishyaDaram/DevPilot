import unittest
from contacts.phones import normalize_phone


class NormalizePhoneTests(unittest.TestCase):
    def test_formatted_ten_digits(self):
        self.assertEqual(normalize_phone("(415) 555-2671"), "+14155552671")

    def test_plain_ten_digits(self):
        self.assertEqual(normalize_phone("4155552671"), "+14155552671")
