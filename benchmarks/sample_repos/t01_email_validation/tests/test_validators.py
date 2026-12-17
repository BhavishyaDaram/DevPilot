import unittest
from accounts.validators import validate_email


class ValidateEmailTests(unittest.TestCase):
    def test_valid(self):
        self.assertTrue(validate_email("user@example.com"))

    def test_no_at(self):
        self.assertFalse(validate_email("plainaddress"))

    def test_double_at(self):
        self.assertFalse(validate_email("a@@b.com"))
