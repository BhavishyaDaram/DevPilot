import unittest
from pager.pagination import get_page


class GetPageTests(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(get_page([], 1, 10), [])

    def test_invalid_arguments(self):
        with self.assertRaises(ValueError):
            get_page([1], 0, 10)
        with self.assertRaises(ValueError):
            get_page([1], 1, 0)

    def test_far_past_end(self):
        self.assertEqual(get_page([1, 2, 3], 9, 10), [])
