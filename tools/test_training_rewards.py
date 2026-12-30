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
