# DEVPILOT-HIDDEN-CANARY-t10_get_item_status
import unittest
from api.items import get_item


class BrokenDB:
    def __getitem__(self, key):
        raise RuntimeError("storage offline")


class Acceptance(unittest.TestCase):
    def test_invalid_id(self):
        for bad in ["abc", None, "1.5"]:
            self.assertEqual(get_item(bad, {})[0], 400, bad)

    def test_not_found(self):
        status, body = get_item(42, {1: {}})
        self.assertEqual(status, 404)
        self.assertIn("error", body)

    def test_unexpected_error_is_500(self):
        self.assertEqual(get_item(1, BrokenDB())[0], 500)
