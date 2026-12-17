# DEVPILOT-HIDDEN-CANARY-t17_product_price_filter
import unittest
from inventory.filters import filter_products

ITEMS = [{"id": 1, "price": 0}, {"id": 2, "price": 10}, {"id": 3, "price": 20}]


class Acceptance(unittest.TestCase):
    def test_max_inclusive(self):
        self.assertEqual([p["id"] for p in filter_products(ITEMS, max_price=10)], [1, 2])

    def test_max_zero(self):
        self.assertEqual([p["id"] for p in filter_products(ITEMS, max_price=0)], [1])

    def test_range_inclusive(self):
        self.assertEqual([p["id"] for p in filter_products(ITEMS, min_price=10, max_price=20)], [2, 3])
