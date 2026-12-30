"""Free team-level claims. Run python -I tools/test_team_level.py after Prepare."""
import json
import os
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight
import rewards


class TeamLevel(unittest.TestCase):
    def setUp(self):
        self.s = s = simfight.session()
        s.list_append, s.list_pop, s.log = Mock(), Mock(), Mock()
        s.rewards.give = Mock(wraps=s.rewards.give)
        if 55 not in rewards.free_milestones():
            self.skipTest("Prepare the team level rewards first.")

    def login(self):
        return self.s.rewards.props({"Backpack_weaponData": {}, "Role_roleData": {}})["TeamLevel_freeReward"]

    def test_capture(self):
        s = self.s
        s.avatar.update(teamLevel=54, rewardCounts={"lifeCounts": {"391": [1, 0]}})
        self.assertEqual(self.login(), [50])
        s.cs_TeamLevel__GiveAllReward(None)
        s.list_pop.assert_called_once_with(s.avatar_id, "TeamLevel_freeReward", 0)
        s.rewards.give.assert_called_once_with("Teamlevel_Normal_50")
        self.assertEqual(s.rewards.counts("lifeCounts")["392"][0], 1)
        s.highs.tell, s.relics.measure, s.relics.count = Mock(), Mock(), Mock()
        s.handbook.check, s.quests.grown, s.combat.props = Mock(), Mock(), Mock(return_value={})
        s.rewards.team_xp(sum(rewards.team_levels()[n]["exp"] for n in range(54, 57)))
        self.assertEqual(s.avatar["teamLevel"], 57)
        s.list_append.assert_called_once_with(s.avatar_id, "TeamLevel_freeReward", 55)
        self.assertEqual(self.login(), [55])
        s.cs_TeamLevel__GiveAllReward(None)
        self.assertEqual(s.rewards.counts("lifeCounts")["393"][0], 1)

    def test_existing_save_and_repeat(self):
        s = self.s
        s.avatar["teamLevel"] = 80
        self.assertEqual(self.login(), [40, 50, 55, 60, 65, 70, 75, 80])
        s.cs_TeamLevel__GiveAllReward(None, 999)
        self.assertEqual([c.args[-1] for c in s.list_pop.call_args_list], list(reversed(range(8))))
        self.assertTrue(all(name.startswith("Teamlevel_Normal_") for name in s.rewards.give.call_args.args))
        s.avatar = json.loads(json.dumps(s.avatar))
        self.assertEqual(self.login(), [])
        s.cs_TeamLevel__GiveAllReward(None)
        s.rewards.give.assert_called_once()

    def test_no_unearned_claim(self):
        self.s.avatar["teamLevel"] = 39
        self.assertEqual(self.login(), [])
        self.s.cs_TeamLevel__GiveAllReward(None, 80)
        self.s.avatar["teamLevel"] = 80
        with patch.object(rewards, "drops_at", return_value=[]):
            self.s.cs_TeamLevel__GiveAllReward(None)
        self.s.rewards.give.assert_not_called()
        self.s.list_pop.assert_not_called()


if __name__ == "__main__":
    unittest.main()
