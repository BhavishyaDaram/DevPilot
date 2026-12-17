# DEVPILOT-HIDDEN-CANARY-t09_create_user_status
import unittest
from api.handlers import create_user


class Acceptance(unittest.TestCase):
    def test_created(self):
        store = {}
        status, body = create_user({"email": "a@b.co", "name": "Ann"}, store)
        self.assertEqual(status, 201)
        self.assertEqual(body, {"email": "a@b.co", "name": "Ann"})
        self.assertIn("a@b.co", store)

    def test_duplicate(self):
        store = {"a@b.co": {"email": "a@b.co", "name": "Ann"}}
        status, body = create_user({"email": "a@b.co", "name": "Other"}, store)
        self.assertEqual(status, 409)
        self.assertIn("error", body)
        self.assertEqual(store["a@b.co"]["name"], "Ann")

    def test_default_name(self):
        self.assertEqual(create_user({"email": "x@y.zz"}, {})[1]["name"], "")
