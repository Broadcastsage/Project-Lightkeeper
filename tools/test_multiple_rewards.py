"""Rewards two or three times from the chest of a strike, without the game: python -I tools/test_multiple_rewards.py. Needs no game data."""
import os
import sys
import unittest
from unittest.mock import Mock

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402, F401
import rewards  # noqa: E402
import strikes  # noqa: E402

BETTER = {"rewardID": "better", "double": 1, "third": 1, "thirdCondition": 7}
USUAL = {"rewardID": "usual", "double": 1, "third": 1, "thirdCondition": 7}


class Chest(unittest.TestCase):
    def setUp(self):
        self.session = session = Mock(avatar={"items": {"5000002": 1, "5000005": 1}})
        self.left, self.open = 0, True
        session.conditions.unlocked = lambda number: self.open
        session.highs.way = lambda gameplay: (BETTER, True) if self.left else (USUAL, False)
        session.highs.take = self.take
        self.rewards = session.rewards = rewards.Rewards(session)
        self.rewards.won, self.rewards.put = Mock(), Mock()
        self.strikes = strikes.Strikes(session)
        self.strikes.gameplay = 1

    def take(self, gameplay):
        self.left -= 1

    def chest(self, times, better=0):
        self.left = better
        self.strikes.found = self.strikes.reward()
        self.rewards.times[b"chest"] = times
        self.strikes.hand_out(b"chest")
        (_, first, box, more), _ = self.rewards.won.call_args
        self.assertEqual((box, self.rewards.times), (b"chest", {}))
        return [first, *more]

    def owned(self):
        return [self.session.avatar["items"].get(item, 0) for item in ("5000002", "5000005")]

    def test_once(self):
        self.assertEqual(self.chest(1), ["usual"])
        self.assertEqual(self.owned(), [1, 1])

    def test_twice(self):
        self.assertEqual(self.chest(2), ["usual"] * 2)
        self.assertEqual(self.owned(), [0, 1])
        self.assertEqual(self.chest(2), ["usual"])  # he has none left

    def test_three_times(self):
        """As the client says: the better ones that are left, and usual ones for the rest."""
        self.assertEqual(self.chest(3, better=2), ["better", "better", "usual"])
        self.assertEqual((self.owned(), self.left), ([1, 0], 0))

    def test_not_yet(self):
        self.open = False
        self.assertEqual(self.chest(3), ["usual"])
        self.assertEqual(self.owned(), [1, 1])


if __name__ == "__main__":
    unittest.main()
