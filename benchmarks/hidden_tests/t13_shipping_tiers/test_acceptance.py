# DEVPILOT-HIDDEN-CANARY-t13_shipping_tiers
import unittest
from shop.shipping import shipping_cost


class Acceptance(unittest.TestCase):
    def test_upper_bounds_inclusive(self):
        self.assertEqual(shipping_cost(1), 5.0)
        self.assertEqual(shipping_cost(5), 10.0)
        self.assertEqual(shipping_cost(20), 25.0)

    def test_just_over_each_bound(self):
        self.assertEqual(shipping_cost(1.01), 10.0)
        self.assertEqual(shipping_cost(5.01), 25.0)
        with self.assertRaises(ValueError):
            shipping_cost(20.01)

    def test_zero(self):
        with self.assertRaises(ValueError):
            shipping_cost(0)
