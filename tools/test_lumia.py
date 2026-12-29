"""Run with python -I tools/test_lumia.py. Uses synthetic reward and activity tables."""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
deps = "anomaly archive artifacts combat emanare enchant gate legacy leviathan playercard strikes trove"
with patch.dict(sys.modules, {name: Mock() for name in deps.split()}):
    import rewards

STRIKE, BLITZ, PREY = 8, 5, 7
TABLES = {
    "ActivityRuleData": {"1": {"gameplayType": STRIKE}, "2": {"gameplayType": PREY}, "3": {"gameplayType": BLITZ}, "4": {"gameplayType": 1},
                         "5": {"gameplayType": 18}, "6": {"gameplayType": STRIKE}},
    "GameplayRewardData": {"1": {"Normal": {"default": {"rewardID": "Strike"}, "weekly": {"rewardID": "Strike_high"}},
                                 "Master": {"default": {"rewardID": "Extra"}}},
                           "2": {"Normal": {"choose1": {"rewardID": "Prey"}}}, "3": {"Normal": {"default": {"rewardID": "Blitz"}}},
                           "4": {"Normal": {"default": {"rewardID": "Strike"}}}}}


class Leaves(unittest.TestCase):
    def setUp(self):
        rewards.combat.table = TABLES.__getitem__
        rewards.leaves.cache_clear()

    def number(self, gameplay, reward, *times):
        given = rewards.lumia(gameplay, reward, *times)
        self.assertLessEqual(set(given), {reward})
        return given.get(reward, {}).get((rewards.LEAF, None), 0)

    def test_what_the_client_shows(self):
        self.assertEqual(rewards.leaves(), {"Strike": 60, "Strike_high": 60, "Prey": 30})

    def test_each_run(self):
        self.assertEqual([self.number(1, "Strike"), self.number(1, "Strike_high"), self.number(2, "Prey")], [60, 60, 30])

    def test_others(self):
        self.assertEqual(self.number(3, "Blitz"), 0)
        self.assertEqual(self.number(4, "Strike"), 60)  # another form of a strike, with the same reward
        self.assertEqual(self.number(5, "Strike"), 0)  # no reward of its own: Strikes.reward gives it that of a strike
        self.assertEqual(self.number(6, "Strike"), 60)  # a strike without one is still a strike
        self.assertEqual(rewards.lumia(1, None), {})

    def test_deployed_team(self):
        self.assertEqual([self.number(1, "Strike", 0.8), self.number(2, "Prey", 1.1)], [48, 33])


if __name__ == "__main__":
    unittest.main()
