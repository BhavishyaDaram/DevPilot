# DEVPILOT-HIDDEN-CANARY-t15_display_name_nulls
import unittest
from users.profile import display_name


class Acceptance(unittest.TestCase):
    def test_missing_keys(self):
        self.assertEqual(display_name({"first": "Ada"}), "Ada")
        self.assertEqual(display_name({"last": "Lovelace"}), "Lovelace")

    def test_none_values(self):
        self.assertEqual(display_name({"nickname": None, "first": None, "last": "Bo"}), "Bo")
        self.assertEqual(display_name({"nickname": None, "first": None, "last": None}), "Anonymous")

    def test_blank_nickname(self):
        self.assertEqual(display_name({"nickname": "   ", "first": "Ada", "last": "L"}), "Ada L")

    def test_no_user(self):
        self.assertEqual(display_name(None), "Anonymous")
        self.assertEqual(display_name({}), "Anonymous")
