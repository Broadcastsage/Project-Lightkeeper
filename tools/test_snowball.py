"""Snowball practice, with prepared tables and level scripts. Run python -I tools/test_snowball.py."""
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight
import missions
import handling
import strikes


class Snowball(unittest.TestCase):
    def test_box_data(self):
        player = simfight.session()
        player.dungeon = 360001
        player.acts.bonus = 2
        with patch("courses.combat.table", return_value={"2": {"redParams": {"speedRatio": 0.12, "damageRatio": 0.3}}}):
            self.assertEqual(player.acts.gift_bonus("speedRatio"), 0.12)
            self.assertEqual(player.acts.gift_bonus("damageRatio"), 0.3)
        with patch("courses.combat.table", return_value={}):
            self.assertEqual(player.acts.gift_bonus("speedRatio"), 0.2)
            self.assertEqual(player.acts.gift_bonus("damageRatio"), 0.5)

    def test_gifts(self):
        player = simfight.session()
        player.dungeon = 360001
        plan = missions.plan(player.dungeon, drill=True)
        if not plan:
            self.skipTest("Prepare Snowball first")
        acts, enemy = player.acts, SimpleNamespace(prefab_id="test")
        player.combat.grow()
        base = player.combat.full["hp"]
        player.combat.life["hp"] = base - 10

        def create(kind, props, pos):
            eid = str(props["entityKey"]).encode()
            player.guids[eid] = 1
            return eid

        player.create_in_space = create
        player.remove_entity = player.guids.pop
        steps = iter(plan)
        acts.begin(next(steps))
        for tier, count in enumerate([8, 10, 8, 10, 8], 1):
            self.assertEqual(len(acts.presents), count)
            eid, spot = next(iter(acts.presents.items()))
            player.position = (2000, 0, 0)
            acts.use(eid)
            self.assertIn(eid, acts.presents)
            player.position = spot
            if tier != 2:  # skip one set
                acts.use(eid)
                self.assertFalse(acts.presents)
                self.assertNotIn(eid, player.guids)
            bonus = 1 if tier == 2 else tier
            player.combat.grow()
            self.assertAlmostEqual(player.combat.full["hp"], base * (1 + bonus / 20))
            self.assertAlmostEqual(player.combat.life["hp"], player.combat.full["hp"] - 10)
            self.assertEqual(acts.struck(None, enemy, {"hit": 1}, 100), 100 + 25 * bonus)
            self.assertEqual(acts.struck(None, enemy, None, 100), 100)
            pace = player.handling.wanted(0)
            for stat in handling.PACES:
                self.assertAlmostEqual(pace[stat + "@add@Pace@entity"], min(handling.MOST_PACE, bonus / 10))
            if tier < 5:
                while acts.winter_wave < 3 * tier:
                    acts.begin(next(steps))
                self.assertNotIn(eid, player.guids)
                acts.use(eid)
                self.assertEqual(acts.bonus, bonus)
        acts.over()
        self.assertEqual(player.combat.full["hp"], base)
        self.assertEqual(player.combat.life["hp"], base)
        self.assertFalse(acts.presents)
        self.assertEqual(acts.struck(None, enemy, {"hit": 1}, 100), 100)
        self.assertNotIn("incSprintSpeed@add@Pace@entity", player.handling.wanted(0))

    def test_cannons(self):
        player = simfight.session()
        player.dungeon = 360001
        plan = missions.plan(player.dungeon, drill=True)
        if not plan:
            self.skipTest("Prepare Snowball first")
        player.slot = ""  # inventory arrived before the first weapon selection
        player.ammo = {"kinetic": ["test", "own", 4, 5]}
        made = {}

        def create(kind, props, pos):
            eid = str(len(made)).encode()
            made[eid] = kind, props, pos
            return eid

        player.create_in_space = create
        acts = player.acts
        acts.begin(plan[0])
        self.assertEqual(len(acts.cannons), 9)
        first, second, *rest = acts.cannons
        key, arm = acts.cannons[first]
        self.assertEqual(made[first][1]["sunshinePrefabID"], "xueqiupao")
        self.assertEqual(made[first][2], missions.place(missions.script(player.dungeon)[key]))
        self.assertEqual(len(acts.snow), 26)
        pile, player.position = next(iter(acts.snow.items()))
        player.remove_entity = lambda eid: made.pop(eid)
        acts.use(pile)
        self.assertIn(pile, acts.snow)
        acts.use(first)
        self.assertEqual(acts.cannon, first)
        self.assertEqual(player.ammo[strikes.HAND][1:], ["o3961", 5, 0])
        acts.use(pile)
        self.assertIn(pile, acts.snow)
        player.ammo[strikes.HAND][2] = 2
        player.position = (2000, 0, 0)
        acts.use(pile)
        self.assertIn(pile, acts.snow)
        player.position = acts.snow[pile]
        acts.use(pile)
        self.assertNotIn(pile, acts.snow)
        self.assertNotIn(pile, made)
        self.assertEqual(player.ammo[strikes.HAND][2:], [5, 0])
        player.ammo[strikes.HAND][2] = 4
        acts.use(pile)
        self.assertEqual(player.ammo[strikes.HAND][2:], [4, 0])
        acts.use(second)
        acts.begin(plan[1])
        self.assertEqual(acts.cannon, first)
        player.ammo[strikes.HAND][2] = 0
        with patch("asyncio.get_running_loop") as loop:
            acts.fired()
            loop.return_value.call_later.assert_called_once_with(1, acts.expire, first)
        acts.expire(first)
        self.assertEqual(player.slot, "kinetic")
        self.assertNotIn(first, acts.cannons)
        acts.use(second)
        acts.expire(first)
        self.assertEqual(acts.cannon, second)
        acts.over()
        self.assertFalse(acts.cannons)
        self.assertFalse(acts.snow)
        self.assertEqual(player.ammo, {"kinetic": ["test", "own", 4, 5]})
        self.assertEqual(player.slot, "kinetic")


if __name__ == "__main__":
    unittest.main()
