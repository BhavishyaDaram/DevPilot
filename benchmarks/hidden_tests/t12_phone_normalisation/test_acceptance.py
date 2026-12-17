# DEVPILOT-HIDDEN-CANARY-t12_phone_normalisation
import unittest
from contacts.phones import normalize_phone


class Acceptance(unittest.TestCase):
    def test_country_code_not_duplicated(self):
        for raw in ["1-415-555-2671", "14155552671", "+1 415 555 2671"]:
            self.assertEqual(normalize_phone(raw), "+14155552671", raw)

    def test_too_short(self):
        for raw in ["555-2671", "", "abc"]:
            with self.assertRaises(ValueError):
                normalize_phone(raw)

    def test_eleven_digits_not_starting_with_one(self):
        with self.assertRaises(ValueError):
            normalize_phone("24155552671")
