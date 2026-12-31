"""Snowball practice, with prepared tables and level scripts. Run python -I tools/test_snowball.py."""
import os
import sys
import unittest
from unittest.mock import patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight
import missions
import strikes


class Snowball(unittest.TestCase):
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
