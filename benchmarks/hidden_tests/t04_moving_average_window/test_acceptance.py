# DEVPILOT-HIDDEN-CANARY-t04_moving_average_window
import unittest
from stats.windows import moving_average


class Acceptance(unittest.TestCase):
    def test_includes_last_window(self):
        self.assertEqual(moving_average([1, 2, 3, 4], 2), [1.5, 2.5, 3.5])

    def test_window_equals_length(self):
        self.assertEqual(moving_average([1, 2, 3], 3), [2.0])

    def test_window_one(self):
        self.assertEqual(moving_average([5], 1), [5.0])
