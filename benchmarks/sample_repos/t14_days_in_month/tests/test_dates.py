import unittest
from calendar_utils.dates import days_in_month


class DaysInMonthTests(unittest.TestCase):
    def test_common(self):
        self.assertEqual(days_in_month(2023, 2), 28)
        self.assertEqual(days_in_month(2024, 2), 29)
        self.assertEqual(days_in_month(2024, 1), 31)
        self.assertEqual(days_in_month(2024, 4), 30)
