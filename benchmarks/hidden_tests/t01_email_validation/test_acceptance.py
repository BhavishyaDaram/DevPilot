# DEVPILOT-HIDDEN-CANARY-t01_email_validation
import unittest
from accounts.validators import validate_email


class Acceptance(unittest.TestCase):
    def test_rejects_empty_parts(self):
        for bad in ["user@", "@example.com", "@", "  @  "]:
            self.assertFalse(validate_email(bad), bad)

    def test_rejects_bad_domains(self):
        for bad in ["a@b", "a@.com", "a@b.", "a@.b."]:
            self.assertFalse(validate_email(bad), bad)

    def test_accepts_valid_and_trims(self):
        for good in ["user@example.com", "first.last@sub.example.org", "  user@example.com  "]:
            self.assertTrue(validate_email(good), good)

    def test_non_string(self):
        self.assertFalse(validate_email(None))
        self.assertFalse(validate_email(123))
