"""Hero Blessing counters on an isolated avatar. Run python -I tools/test_blessing.py after Prepare."""
import json
import os
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight
import blessing
import characters
import gate
import season


@unittest.skipUnless(season.combat.table("HeroBlessingTaskData"), "Prepare the Hero Blessing tables")
class Blessing(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(gate, "SEASON", 7))
        self.clock = season.moment("[GT]2026-12-28 14:00:00")
        self.enterContext(patch.object(season.time, "time", side_effect=lambda: self.clock))
        self.enterContext(patch.object(blessing, "time", season.time))
        self.s = s = simfight.session()
        s.entity_call, s.set_attr, s.log, s.list_append = Mock(), Mock(), Mock(), Mock()
        s.rewards.props({"Backpack_weaponData": {}, "Role_roleData": {}})
        self.one, self.two = list(characters.everybody())[:2]
        self.choose = lambda role: s.cs_HeroBlessing__ChooseHero(None, role)

    def test_bounty_recording(self):
        s = self.s
        s.handbook.receive("Bounty_Reward_High")
        self.choose(self.one)
        props = s.season.props()
        self.assertEqual(props["HeroBlessing_targetData"], {181101: 0, 181102: 0, 181103: 0, 181104: 0})
        for _ in range(8):
            s.handbook.receive("Bounty_Reward_Normal")
        self.assertEqual(s.season.props()["HeroBlessing_targetData"][181102], 8)
        s.avatar = json.loads(json.dumps(s.avatar))
        s.season = season.Season(s)
        for _ in range(4):
            s.handbook.receive("Bounty_Reward_High")
        props = s.season.props()
        self.assertEqual(props["HeroBlessing_targetData"][181102], 2)
        self.assertEqual(props["HeroBlessing_taskData"], {181102: 1})
        self.assertEqual((props["HeroBlessing_progress"], props["HeroBlessing_level"]), (125, 1))

    def test_limit_and_reselection(self):
        s = self.s
        self.choose(self.one)
        for _ in range(42):
            s.handbook.receive("Bounty_Reward_Normal")
        self.choose(self.two)
        props = s.season.props()
        self.assertEqual(props["HeroBlessing_progress"], 500)
        self.assertEqual(props["HeroBlessing_taskData"], {181102: 4})
        self.assertEqual(props["HeroBlessing_targetData"][181102], 0)
        self.clock += 7 * 86400
        s.handbook.receive("Bounty_Reward_High")
        self.assertEqual(s.season.props()["HeroBlessing_targetData"][181102], 1)
        self.clock += 70 * 86400
        self.assertNotIn("HeroBlessing_progress", s.season.props())

    def test_batch_at_limit(self):
        self.choose(self.one)
        self.s.rewards.give(show=False, Test={(66011002, None): 9})
        props = self.s.season.props()
        self.assertEqual(props["HeroBlessing_progress"], 500)
        self.assertEqual(props["HeroBlessing_taskData"], {181104: 4})
        self.assertEqual(props["HeroBlessing_targetData"][181104], 0)

    def test_failed_item(self):
        s = self.s
        self.choose(self.one)
        with patch.object(s.rewards, "add_record", return_value=None):
            s.rewards.give(show=False, Test={(66011002, None): 3})
        self.assertEqual(s.season.props()["HeroBlessing_targetData"][181104], 0)

    def test_matching_role_and_item(self):
        s = self.s
        self.choose(self.one)
        s.characters.role = self.two
        s.season.won(9210602, 90)
        self.assertEqual(s.season.props()["HeroBlessing_targetData"][181101], 0)
        s.characters.role = self.one
        s.season.won(9210602, 90)
        self.assertEqual(s.season.props()["HeroBlessing_targetData"][181101], 1)
        s.rewards.give(show=False, Test={(66011002, None): 3})
        props = s.season.props()
        self.assertEqual(props["HeroBlessing_targetData"][181104], 1)
        self.assertEqual(props["HeroBlessing_taskData"], {181104: 1})


if __name__ == "__main__":
    unittest.main()
