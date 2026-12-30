"""Rewards two or three times from the chest of a strike, without the game: python -I tools/test_multiple_rewards.py. Needs no game data."""
import os
import sys
import unittest
from unittest.mock import Mock, patch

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

    def test_the_call_of_the_client(self):
        """As it was in the log of a run: the number comes with the call, just before the chest is used."""
        for args, times in (((2,), 2), ((3,), 3), ((), 1)):
            rewards.Handlers.cs_NeedUseSPB(Mock(rewards=self.rewards), b"chest", *args)
            self.assertEqual(self.rewards.times.pop(b"chest"), times)

    def test_the_cores_of_a_week(self):
        """The Legendary Campaign: each weekly reward counts, and after the last core there are usual ones."""
        ways = {"1": {"Normal": {"weekly": {"rewardID": "weekly", "double": 1, "third": 1}}}}
        rolled = lambda reward, rank: {(strikes.CORE, None): 4 if reward == "weekly" else 0}  # noqa: E731
        with patch.object(strikes.combat, "table", lambda name: ways if name == "GameplayRewardData" else {}), \
                patch.object(strikes, "rules", lambda gameplay: {"gameplayType": strikes.LEGENDARY, "entranceID": 5}), \
                patch.object(strikes.rewards, "roll", rolled), patch.object(rewards.Rewards, "rank", 1):
            for times, before, got, cores in ((2, 4, ["weekly"] * 2, 12), (3, 4, ["weekly", "weekly", "usual"], 12), (1, 4, ["weekly"], 8)):
                with self.subTest(times=times):
                    self.setUp()
                    state = {"cores": {"5": before}, "tasks": []}
                    self.strikes.legend = lambda: state
                    self.strikes.found = self.strikes.reward()
                    self.strikes.count_cores(self.strikes.found)  # legend_won
                    self.rewards.times[b"chest"] = times
                    self.strikes.hand_out(b"chest")
                    (_, first, _, more), _ = self.rewards.won.call_args
                    self.assertEqual(([first, *more], self.strikes.cores()), (got, cores))
                    path, value, _ = [call[0][1:] for call in self.session.set_attr.call_args_list if call[0][1][0] == "Gameplay_lmWeeklyItemLimit"][-1]
                    self.assertEqual((path[1], value), (5, cores))


if __name__ == "__main__":
    unittest.main()
