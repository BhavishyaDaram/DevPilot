import unittest
from netutil.retry import fetch_with_retry


class FetchTests(unittest.TestCase):
    def test_success_first_try(self):
        self.assertEqual(fetch_with_retry(lambda: "ok"), "ok")

    def test_other_errors_propagate(self):
        def boom():
            raise ValueError("x")
        with self.assertRaises(ValueError):
            fetch_with_retry(boom)
