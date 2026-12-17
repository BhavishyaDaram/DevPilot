# DEVPILOT-HIDDEN-CANARY-t08_retry_connection
import unittest
from netutil.retry import fetch_with_retry


class Flaky:
    def __init__(self, failures, exc=ConnectionError):
        self.failures, self.calls, self.exc = failures, 0, exc

    def __call__(self):
        self.calls += 1
        if self.calls <= self.failures:
            raise self.exc("down")
        return "ok"


class Acceptance(unittest.TestCase):
    def test_recovers(self):
        f = Flaky(2)
        self.assertEqual(fetch_with_retry(f, retries=3), "ok")
        self.assertEqual(f.calls, 3)

    def test_gives_up(self):
        f = Flaky(99)
        with self.assertRaises(ConnectionError):
            fetch_with_retry(f, retries=2)
        self.assertEqual(f.calls, 3)

    def test_zero_retries(self):
        f = Flaky(1)
        with self.assertRaises(ConnectionError):
            fetch_with_retry(f, retries=0)
        self.assertEqual(f.calls, 1)

    def test_other_exception_not_retried(self):
        f = Flaky(5, exc=ValueError)
        with self.assertRaises(ValueError):
            fetch_with_retry(f, retries=3)
        self.assertEqual(f.calls, 1)
