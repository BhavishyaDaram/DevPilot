import unittest
from api.items import get_item


class GetItemTests(unittest.TestCase):
    def test_found(self):
        self.assertEqual(get_item(1, {1: {"name": "pen"}}), (200, {"name": "pen"}))

    def test_found_string_id(self):
        self.assertEqual(get_item("1", {1: {"name": "pen"}})[0], 200)
