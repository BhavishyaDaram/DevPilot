import unittest
from api.handlers import create_user


class CreateUserTests(unittest.TestCase):
    def test_missing_email(self):
        self.assertEqual(create_user({}, {})[0], 400)

    def test_none_payload(self):
        self.assertEqual(create_user(None, {})[0], 400)
