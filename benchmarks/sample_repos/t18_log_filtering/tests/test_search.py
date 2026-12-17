import unittest
from logs.search import filter_logs

E = [
    {"ts": "2026-01-01T10:00", "level": "INFO", "msg": "started"},
    {"ts": "2026-01-01T11:00", "level": "ERROR", "msg": "crashed"},
]


class FilterLogsTests(unittest.TestCase):
    def test_no_filters(self):
        self.assertEqual(filter_logs(E), E)

    def test_since(self):
        self.assertEqual(filter_logs(E, since="2026-01-01T10:30"), [E[1]])
