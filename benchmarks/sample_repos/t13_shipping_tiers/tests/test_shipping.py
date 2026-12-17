import unittest
from shop.shipping import shipping_cost


class ShippingTests(unittest.TestCase):
    def test_mid_tiers(self):
        self.assertEqual(shipping_cost(0.5), 5.0)
        self.assertEqual(shipping_cost(3), 10.0)
        self.assertEqual(shipping_cost(10), 25.0)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            shipping_cost(-1)
        with self.assertRaises(ValueError):
            shipping_cost(25)
