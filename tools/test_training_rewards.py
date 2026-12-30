"""Handbook milestones. Run python -I tools/test_training_rewards.py with prepared tables."""
import os
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight
import bootcamp


class Rewards(unittest.TestCase):
    def setUp(self):
        self.session = s = simfight.session()
        s.entity_call, s.log = Mock(), Mock()
        s.avatar.pop("lessonRewards", None)
        s.avatar["lessons"] = []

    def test_handbook_lessons(self):
        import handbook
        s = self.session
        if not {998001, 998002, 998004} <= bootcamp.lessons().keys():
            self.skipTest("Prepare the basic lessons")
        s.rewards.give, s.list_append, s.set_attr = Mock(), Mock(), Mock()
        s.handbook.state()["level"] = 4
        s.handbook.props()
        s.handbook.check()
        self.assertIn(120053, s.handbook.told)
        self.assertTrue(handbook.possible(120053))
        with patch.object(bootcamp, "lessons", return_value={}):
            self.assertFalse(handbook.possible.__wrapped__(120053))
        for place, goal in ((998001, 120127), (998002, 120053), (998004, 120131)):
            self.assertEqual(s.handbook.count(goal), 0)
            bootcamp.finished(s, place)
            s.handbook.check()
            self.assertIn(goal, s.handbook.state()["ready"])
        s.avatar["lessons"] += [d for d, row in bootcamp.lessons().items() if row.get("trial")]
        self.assertEqual(s.handbook.count(120141), 0)
        roles = [d for d, row in bootcamp.lessons().items() if bootcamp.category(row) == "2"]
        s.avatar["lessons"].extend([roles[0], roles[0]])
        self.assertEqual(s.handbook.count(120141), 1)
        self.assertEqual(s.handbook.count(120156), 1)
        s.avatar["lessons"].extend(roles[1:3])
        self.assertEqual(s.handbook.count(120156), 3)

    def test_other_activities(self):
        import duels
        s = self.session
        s.avatar["finished"] = {str(duels.GAMEPLAY): 6}
        self.assertEqual(s.handbook.count(120162), 5)
        self.assertEqual(s.handbook.count(120157), 0)  # PvP only
        self.assertEqual(s.handbook.count(120177), 0)
        s.fishing.saved["fish"] = {"1": {"historyCount": 3}}
        self.assertEqual(s.handbook.count(120177), 1)

    def test_installed_lessons(self):
        tables = bootcamp.combat.table("TrainingRewardData")
        if not tables or not bootcamp.lessons():
            self.skipTest("Prepare training rewards first")
        s = self.session
        s.rewards.give = Mock(wraps=s.rewards.give)
        for dungeon in bootcamp.lessons():
            bootcamp.finished(s, dungeon)
            bootcamp.finished(s, dungeon)
        expected = set()
        for group, rows in tables.items():
            total = sum(bootcamp.category(row) == group for row in bootcamp.lessons().values())
            for key, row in rows.items():
                if total >= row["finishNum"] and bootcamp.combat.table("RewardDetail").get(row["finishReward"]):
                    expected.add(f"{group}/{key}")
        self.assertTrue(expected)
        self.assertEqual(set(s.avatar["lessonRewards"]), expected)
        self.assertEqual(s.rewards.give.call_count, len(expected))

    def test_old_save_and_missing_data(self):
        s = self.session
        s.rewards.give = Mock()
        s.avatar["lessons"] = [11, 12, 13, 13]
        lessons = {11: {"id": 1}, 12: {"id": 2}, 13: {"roleID": "role"}, 14: {"trial": True}}
        groups = {"1": {str(n): {"finishNum": n, "finishReward": "same"} for n in range(1, 4)},
                  "2": {"1": {"finishNum": 2, "finishReward": "other"}},
                  "4": {"1": {"finishNum": 1, "finishReward": "trial"}}}
        tables = {"TrainingRewardData": {}, "RewardDetail": {"same": {"a": {}}, "trial": {"a": {}}}}
        with patch.object(bootcamp, "dungeons", return_value=set(lessons)), patch.object(bootcamp, "lessons", return_value=lessons), \
                patch.object(bootcamp.combat, "table", side_effect=tables.get):
            bootcamp.finished(s, 11)
            s.rewards.give.assert_not_called()
            tables["TrainingRewardData"] = groups
            bootcamp.finished(s, 11)
            bootcamp.finished(s, 12)
            bootcamp.finished(s, 13)
            bootcamp.finished(s, 14)
            bootcamp.finished(s, 14)
            self.assertEqual([c.args[0] for c in s.rewards.give.call_args_list], ["same", "same", "trial"])
            self.assertEqual(s.avatar["lessonRewards"], ["1/1", "1/2", "4/1"])


if __name__ == "__main__":
    unittest.main()
