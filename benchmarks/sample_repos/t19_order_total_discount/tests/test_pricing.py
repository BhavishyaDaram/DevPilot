import unittest
from decimal import Decimal
from orders.pricing import order_total


class OrderTotalTests(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(order_total([]), Decimal("0.00"))

    def test_no_coupon(self):
        self.assertEqual(order_total([{"price": 10, "qty": 3}]), Decimal("38.39"))

    def test_free_shipping_without_coupon(self):
        self.assertEqual(order_total([{"price": 25, "qty": 2}]), Decimal("54.00"))
