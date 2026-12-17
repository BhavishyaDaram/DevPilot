import unittest
from game.leaderboard import rank


class RankTests(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(rank([]), [])

    def test_single(self):
        self.assertEqual(rank([("ann", 5)]), [("ann", 5)])
