# DEVPILOT-HIDDEN-CANARY-t05_leaderboard_order
import unittest
from game.leaderboard import rank


class Acceptance(unittest.TestCase):
    def test_descending(self):
        self.assertEqual(rank([("a", 1), ("b", 9), ("c", 5)]), [("b", 9), ("c", 5), ("a", 1)])

    def test_ties_by_name(self):
        self.assertEqual(rank([("zed", 7), ("amy", 7), ("bob", 9)]), [("bob", 9), ("amy", 7), ("zed", 7)])
