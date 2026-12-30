"""The messages about a kill in a match: python -I tools/test_killfeed.py. Without the game."""
import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import killfeed


class Feed(unittest.TestCase):
    def setUp(self):
        self.now, self.feed = 100.0, killfeed.Feed()
        clock = patch.object(killfeed.time, "monotonic", lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)

    def test_double_and_triple(self):
        numbers = []
        for wait in (0, 3, 3, 6):
            self.now += wait
            numbers.append(self.feed.killed("b", "a")[0]["killNum"])
        self.assertEqual(numbers, [1, 2, 3, 1])

    def test_a_death_ends_the_row(self):
        self.assertEqual([self.feed.killed("b", "a")[3] for _ in range(4)], [1, 2, 3, 4])
        special, _, _, row = self.feed.killed("a", "b")
        self.assertEqual((special["shutDown"], row), (True, 1))
        special, _, _, row = self.feed.killed("b", "a")
        self.assertEqual((special["shutDown"], special["killNum"], row), (False, 1, 1))

    def test_first(self):
        self.assertEqual([self.feed.killed("b", "a")[0]["firstKill"] for _ in range(2)], [True, False])

    def test_revenge_only_once(self):
        self.feed.killed("b", "a")
        self.assertEqual([self.feed.killed("a", "b")[2], self.feed.killed("a", "b")[2]], [True, False])

    def test_who_has_helped(self):
        self.feed.hurt("b", "slow")
        self.now += 11
        for one in "a", "c":
            self.feed.hurt("b", one)
        self.assertEqual(self.feed.killed("b", "a")[1], ["c"])
        self.assertEqual(self.feed.killed("b", "a")[1], [])  # he has a new life


if __name__ == "__main__":
    unittest.main()
