# DEVPILOT-HIDDEN-CANARY-t19_order_total_discount
import unittest
from decimal import Decimal
from orders.pricing import order_total


class Acceptance(unittest.TestCase):
    def test_tax_on_discounted_amount(self):
        self.assertEqual(order_total([{"price": 30, "qty": 2}], "SAVE10"), Decimal("58.32"))

    def test_shipping_threshold_uses_discounted_subtotal(self):
        self.assertEqual(order_total([{"price": 55, "qty": 1}], "SAVE10"), Decimal("59.45"))

    def test_unknown_coupon_ignored(self):
        self.assertEqual(order_total([{"price": 10, "qty": 3}], "BOGUS"), Decimal("38.39"))
