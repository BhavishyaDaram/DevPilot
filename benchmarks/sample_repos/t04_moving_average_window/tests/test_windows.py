import unittest
from stats.windows import moving_average


class MovingAverageTests(unittest.TestCase):
    def test_invalid_window(self):
        with self.assertRaises(ValueError):
            moving_average([1, 2, 3], 0)

    def test_window_longer_than_data(self):
        self.assertEqual(moving_average([1, 2], 5), [])
