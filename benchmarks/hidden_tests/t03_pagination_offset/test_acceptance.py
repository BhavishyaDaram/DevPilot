# DEVPILOT-HIDDEN-CANARY-t03_pagination_offset
import unittest
from pager.pagination import get_page


class Acceptance(unittest.TestCase):
    def test_first_page(self):
        self.assertEqual(get_page(list(range(25)), 1, 10), list(range(10)))

    def test_second_page(self):
        self.assertEqual(get_page(list(range(25)), 2, 10), list(range(10, 20)))

    def test_last_partial_page(self):
        self.assertEqual(get_page(list(range(25)), 3, 10), [20, 21, 22, 23, 24])

    def test_page_just_past_end(self):
        self.assertEqual(get_page(list(range(20)), 3, 10), [])
