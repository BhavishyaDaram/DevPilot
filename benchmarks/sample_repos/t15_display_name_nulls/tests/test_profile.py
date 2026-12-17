import unittest
from users.profile import display_name


class DisplayNameTests(unittest.TestCase):
    def test_nickname(self):
        self.assertEqual(display_name({"nickname": "Sam", "first": "Samuel", "last": "Jones"}), "Sam")

    def test_full_name(self):
        self.assertEqual(display_name({"nickname": "", "first": "Ada", "last": "Lovelace"}), "Ada Lovelace")
