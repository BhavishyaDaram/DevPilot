# DEVPILOT-HIDDEN-CANARY-t18_log_filtering
import unittest
from logs.search import filter_logs

E = [
    {"ts": "1", "level": "DEBUG", "msg": "cache warm"},
    {"ts": "2", "level": "INFO", "msg": "request ok"},
    {"ts": "3", "level": "WARNING", "msg": "Slow Timeout risk"},
    {"ts": "4", "level": "ERROR", "msg": "db TIMEOUT"},
]


class Acceptance(unittest.TestCase):
    def test_minimum_level(self):
        self.assertEqual([e["ts"] for e in filter_logs(E, level="WARNING")], ["3", "4"])
        self.assertEqual([e["ts"] for e in filter_logs(E, level="DEBUG")], ["1", "2", "3", "4"])

    def test_case_insensitive_contains(self):
        self.assertEqual([e["ts"] for e in filter_logs(E, contains="timeout")], ["3", "4"])
        self.assertEqual([e["ts"] for e in filter_logs(E, contains="TIMEOUT")], ["3", "4"])

    def test_combined(self):
        self.assertEqual([e["ts"] for e in filter_logs(E, level="ERROR", contains="timeout", since="4")], ["4"])
