import unittest
from inventory.filters import filter_products

ITEMS = [{"id": 1, "price": 5, "in_stock": True}, {"id": 2, "price": 15, "in_stock": False}]


class FilterTests(unittest.TestCase):
    def test_no_filters(self):
        self.assertEqual(filter_products(ITEMS), ITEMS)

    def test_min_price(self):
        self.assertEqual([p["id"] for p in filter_products(ITEMS, min_price=10)], [2])

    def test_in_stock(self):
        self.assertEqual([p["id"] for p in filter_products(ITEMS, in_stock_only=True)], [1])
