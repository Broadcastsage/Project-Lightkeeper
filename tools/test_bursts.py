"""Cursed Thralls and Exploder Shanks. Run python -I tools/test_bursts.py with prepared monster skills."""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.append(str(Path(__file__).resolve().parent))
import simfight
import combat
import enemies


class Bursts(unittest.TestCase):
    def setUp(self):
        self.session = Mock(avatar_id=b"player", position=(0, 0, 0), monsters={b"one": 100})
        self.fight = combat.Combat(self.session)
        self.session.training.scene, self.session.training.level = 1, 1
        self.session.dungeon, self.session.strikes.scene, self.session.nine.scene = None, None, None
        self.session.avatar = {}
        self.session.combat = self.fight
        self.fight.wound = Mock()
        self.session.enemies.alive.return_value = []
        self.session.enemies.standing.return_value = [self.session]

    def enemy(self, kind):
        if kind not in combat.table("BasePrefab/MonsterPrefab"):
            self.skipTest("Prepare the monster prefabs first.")
        return enemies.Enemy(b"one", kind, [1, 0, 0], 0, self.fight)

    def test_windup(self):
        for kind, skill in (("Common_Hive_Thrall_Cursed_Normal", "MS_Thrall_Bomber_00"),
                            ("Common_Hive_Thrall_Cursed_Elite", "MS_Thrall_Bomber_00"),
                            ("Station_Explore_Hive_Thrall_Cursed_Elite", "MS_Thrall_Bomber_00"),
                            ("Common_Fallen_Shank_Exploder_Normal", "MS_Shank_Exploder_00")):
            with self.subTest(kind=kind):
                enemy = self.enemy(kind)
                self.assertEqual(combat.named(kind)[0].count(skill), 1)
                self.assertEqual(combat.BURSTS[enemy.bursts], skill)
                self.assertEqual(self.fight.blow(enemy, 1, 10), skill)
                self.fight.strike(enemy, skill, 10)
                self.assertEqual([call[0] for call in enemy.strike if call[1] == self.fight.burst],
                                 [10 + enemy.blows[skill].seconds])
        self.assertIsNone(self.enemy("Common_Hive_Thrall_Default_Normal").bursts)

    @patch("combat.asyncio.get_running_loop")
    def test_completed_attack(self, loop):
        enemy = self.enemy("Station_Explore_Hive_Thrall_Cursed_Elite")
        self.fight.strike(enemy, "MS_Thrall_Bomber_00", 10)
        self.fight.go_on(enemy, 100)
        self.fight.go_on(enemy, 101)
        self.session.beaten.assert_called_once_with(enemy.eid)
        loop.return_value.call_later.assert_called_once()
        self.assertFalse(any(call.args[0] == "Audio.PlaySkillEventByServer" for call in self.session.entity_call.call_args_list))

    @patch("combat.asyncio.get_running_loop")
    def test_shot_during_windup(self, loop):
        enemy = self.enemy("Common_Hive_Thrall_Cursed_Normal")
        self.fight.strike(enemy, "MS_Thrall_Bomber_00", 10)
        self.fight.burst(enemy)
        self.assertFalse(enemy.strike)
        self.assertEqual(self.session.monsters[enemy.eid], 0)
        self.session.beaten.assert_called_once_with(enemy.eid)
        delay, callback, who, end = loop.return_value.call_later.call_args.args
        self.assertEqual(delay, combat.FUSE)
        enemy.sees_him = Mock(return_value=True)
        callback(who, end)
        self.fight.wound.assert_called_once()
        self.assertGreater(self.fight.wound.call_args.args[1], 0)
        self.session.position = [100, 0, 0]
        callback(who, end)
        self.fight.wound.assert_called_once()


if __name__ == "__main__":
    unittest.main()
