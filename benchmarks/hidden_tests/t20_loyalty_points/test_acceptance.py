# DEVPILOT-HIDDEN-CANARY-t20_loyalty_points
import unittest
from loyalty.points import points_for_purchase


class Acceptance(unittest.TestCase):
    def test_bonus_before_multiplier(self):
        self.assertEqual(points_for_purchase(200, "gold"), 375)
        self.assertEqual(points_for_purchase(300, "platinum"), 700)

    def test_floor_not_round(self):
        self.assertEqual(points_for_purchase(99.99, "silver"), 123)
        self.assertEqual(points_for_purchase(10.5, "gold"), 15)

    def test_just_below_bonus(self):
        self.assertEqual(points_for_purchase(199.99, "platinum"), 398)
