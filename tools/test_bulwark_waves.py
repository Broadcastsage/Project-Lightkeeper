"""Simulate every prepared Bulwark wave. Run python -I tools/test_bulwark_waves.py."""
import asyncio
import os
import sys
import unittest
from unittest.mock import Mock

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import test_activity_routes as routes
import bulwark
import strikes


class Waves(unittest.TestCase):
    def test_schedules(self):
        entries = [int(key) for key, row in strikes.combat.table("ActivityRuleData").items()
                   if row.get("gameplayType") == bulwark.TYPE and bulwark.dungeon(int(key))]
        if not entries:
            self.skipTest("Prepare Bulwark first")
        for number in sorted(entries):
            with self.subTest(number=number):
                asyncio.run(self.clear(number))

    async def clear(self, number):
        session = routes.player()
        session.avatar["teamLevel"] = 999
        session.rewards.supply = Mock(return_value=[])
        run, defense = session.strikes, session.bulwark
        run.requested = number
        run.tick(0)
        list(run.plan)
        run.arrive()
        run.begin()
        next(defense.plan)
        self.assertTrue(defense.waves)
        health = defense.health
        for wave in range(1, len(defense.waves) + 1):
            next(defense.plan)
            self.assertEqual(defense.round, wave)
            defense.ready = True
            next(defense.plan)
            count = len(defense.coming)
            self.assertGreater(count, 0)
            defense.spawn(float("inf"))
            self.assertFalse(defense.coming)
            self.assertEqual(len(defense.walking), count)
            for enemy in list(defense.walking):
                self.assertTrue(enemy.way)
                # Resolve the kill directly. No tower damage, movement or elapsed battle time.
                defense.killed(enemy)
                session.enemies.vanish(enemy)
            self.assertFalse(defense.walking)
            self.assertEqual(defense.health, health)
        next(defense.plan)
        self.assertIsNone(next(defense.plan, None))
        if number == bulwark.EVOLUTION and bulwark.table("TowerAdvancePerkData"):
            self.assertEqual(len(set(defense.talents)), 1 + sum(bool(row.get("openShop")) for row in defense.waves.values()))
            self.assertFalse(defense.choices)
        self.assertTrue(run.done)
        self.assertEqual(sum(call.args[0] == "Dungeon.Succeed" for call in session.entity_call.call_args_list), 1)


if __name__ == "__main__":
    unittest.main()
