"""Drive all prepared Prey rounds with lethal hits. Run python -I tools/test_prey_clears.py."""
import asyncio
import os
import random
import sys
import unittest
from unittest.mock import Mock

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import test_activity_routes as routes
import prey
import strikes


class Clears(unittest.TestCase):
    def test_all(self):
        known = routes.player().strikes.known
        entries = [int(key) for key, row in strikes.combat.table("ActivityRuleData").items()
                   if row.get("gameplayType") == prey.TYPE and prey.dungeon(int(key)) and known(int(key))]
        if not entries:
            self.skipTest("Prepare Prey first")
        self.addCleanup(random.setstate, random.getstate())
        for number in sorted(entries):
            with self.subTest(number=number):
                random.seed(number)
                asyncio.run(self.clear(number))

    async def clear(self, number):
        session = routes.player()
        session.avatar["teamLevel"] = 999
        session.rewards.supply = Mock(return_value=[])
        session.rewards.leave = Mock()
        run, game = session.strikes, session.prey
        run.requested = number
        run.tick(0)
        list(run.plan)
        run.arrive()
        run.begin()
        expected = len(game.hardest.rules["highDifficultyMaxScore"]) if game.hardest else prey.conf(number)["maxRound"]
        fought = set()
        for _ in range(500):
            session.arrived = session.settled = True
            if next(game.plan, None) is None:
                break
            if game.running:
                for enemy in session.enemies.alive():
                    if game.score >= game.most:  # hard scores carry over. Leave the next round something to earn.
                        break
                    fought.add(game.round)
                    session.damage(enemy.eid, {}, 1e9)
            elif game.offer and game.sure is False:
                game.select(0)
                game.confirm()
        self.assertEqual(fought, set(range(1, expected + 1)))
        if game.hardest:
            self.assertEqual(game.hardest.passed, expected)
        self.assertTrue(run.done)
        self.assertEqual(sum(call.args[0] == "Dungeon.Succeed" for call in session.entity_call.call_args_list), 1)


if __name__ == "__main__":
    unittest.main()
