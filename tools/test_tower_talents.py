"""Evolution practice. Run python -I tools/test_tower_talents.py after Prepare."""
import asyncio
import os
import sys
import unittest
from unittest.mock import patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import test_activity_routes as routes
import bulwark
import towers


@unittest.skipUnless(bulwark.table("TowerAdvancePerkData"), "Prepare Evolution talents first")
class Talents(unittest.TestCase):
    def test_choices(self):
        asyncio.run(self.play())

    async def play(self):
        session = routes.player()
        session.avatar["teamLevel"] = 999
        run, game = session.strikes, session.bulwark
        run.requested = bulwark.EVOLUTION
        run.tick(0)
        list(run.plan)
        run.arrive()
        run.begin()
        next(game.plan)
        with patch("bulwark.time.monotonic", return_value=0.0) as clock:
            next(game.plan)
            self.assertFalse(game.choices)
            clock.return_value = bulwark.PREPARE[0] - 14
            next(game.plan)
        self.assertEqual(len(set(game.choices)), 3)
        self.assertFalse(game.cards)
        pick, other, _ = game.choices
        session.cs_TowerDefense__SelectTalent(None, -1)
        session.cs_TowerDefense__SelectTalent(None, float(pick))
        self.assertFalse(game.talents)
        for number in (pick, pick, other):
            session.cs_TowerDefense__SelectTalent(None, number)
        self.assertEqual(game.talents, [pick])
        self.assertTrue(game.fight.bonuses)
        session.cs_TowerDefense__ShowTalentList(None)
        session.entity_call.assert_called_with("TowerDefense.OnTalentListSync", [pick], eid=session.avatar_id)
        game.prepare(4)
        self.assertEqual(len(set(game.choices)), 3)
        self.assertNotIn(pick, game.choices)
        game.leave()
        self.assertFalse(game.fight.bonuses or game.choices or game.talents)

    def test_rates(self):
        game = bulwark.Bulwark(None)
        groups = bulwark.table("TowerExternalData")
        for row in bulwark.table("TowerAdvancePerkData").values():
            with self.subTest(item=row["itemID"]):
                fight = towers.Fight(game)
                fight.talent(row)
                self.assertTrue(fight.bonuses)
                for group, info in groups.items():
                    match = group in row["tagList"] or bool({4, info["element"]}.intersection(row.get("element", [])))
                    self.assertEqual(int(group) in fight.bonuses, match)
                    if not match:
                        continue
                    tower = towers.Tower(None, None, info["refIDs"][0], [0, 0, 0])
                    base = tower.reach
                    fight.adjust(tower)
                    perk = int(row["perkList"][0][-3:])
                    ratio = 1 + row["rate"]
                    self.assertAlmostEqual(tower.pace, ratio if perk in (85, 88, 91) else 1)
                    self.assertAlmostEqual(tower.reach, base * (ratio if perk in (86, 89, 92) else 1))
                    self.assertAlmostEqual(fight.force(tower, towers.HIT, info["element"]),
                                           ratio if perk in (84, 87, 90, 93, 94, 95) else 1)
                    self.assertAlmostEqual(fight.force(tower, towers.HIT, None),
                                           ratio if perk in (84, 87, 90) else 1)


if __name__ == "__main__":
    unittest.main()
