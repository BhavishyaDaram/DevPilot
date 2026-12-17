# DEVPILOT-HIDDEN-CANARY-t14_days_in_month
import unittest
from calendar_utils.dates import days_in_month


class Acceptance(unittest.TestCase):
    def test_century_non_leap(self):
        self.assertEqual(days_in_month(1900, 2), 28)
        self.assertEqual(days_in_month(2100, 2), 28)

    def test_century_leap(self):
        self.assertEqual(days_in_month(2000, 2), 29)
        self.assertEqual(days_in_month(2400, 2), 29)

    def test_invalid_month(self):
        for m in [0, 13, -1]:
            with self.assertRaises(ValueError):
                days_in_month(2024, m)
