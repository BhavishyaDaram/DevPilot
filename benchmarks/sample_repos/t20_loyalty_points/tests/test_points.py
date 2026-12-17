import unittest
from loyalty.points import points_for_purchase


class PointsTests(unittest.TestCase):
    def test_bronze(self):
        self.assertEqual(points_for_purchase(10, "bronze"), 10)

    def test_bronze_with_bonus(self):
        self.assertEqual(points_for_purchase(250, "bronze"), 300)

    def test_unknown_tier(self):
        with self.assertRaises(ValueError):
            points_for_purchase(10, "diamond")
