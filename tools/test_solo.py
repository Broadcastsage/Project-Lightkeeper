"""The help for a fireteam that is not full (docs/live.md). python -I tools/test_solo.py. Needs your own runtime/tables, see simfight.py."""
import os
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402, F401
import hardprey  # noqa: E402
import leviathan  # noqa: E402
import mutated  # noqa: E402
import prey  # noqa: E402
import shields  # noqa: E402
import solo  # noqa: E402


PLAYERS = solo.players


def team(number):
    return patch.object(solo, "players", lambda session: number)


class Solo(unittest.TestCase):
    def setUp(self):
        self.enterContext(team(1))  # without another number

    def test_how_many_there_are(self):
        host, guest = simfight.session(), simfight.session()
        with patch.object(solo, "players", PLAYERS):
            self.assertEqual(solo.players(host), 1)
            host.crew.guests, guest.crew.host = [guest], host
            self.assertEqual((solo.players(host), solo.players(guest)), (2, 2))

    def test_a_full_team_gets_the_live_numbers(self):
        for number, share, factor in ((0, 1 / 3, 0.5), (1, 1 / 3, 0.5), (2, 2 / 3, 0.6), (3, 1, 0.7), (6, 1, 1), (7, 1, 1)):
            with team(number):
                self.assertAlmostEqual(solo.share(None), share)
                self.assertAlmostEqual(solo.between(None, 0.5, 6), factor)

    def test_prey(self):
        for number, normal, hard in ((1, 1000, 3000), (2, 2000, 6000), (3, 3000, 9000)):
            game = Mock(hard=False)
            with team(number), patch.object(prey, "conf", lambda gameplay: {"maxScore": [3000]}):
                self.assertEqual(prey.Prey.goal.fget(game), normal)
                self.assertEqual(hardprey.Hard.goal(Mock(rules={"highDifficultyMaxScore": [9000]}), 1), hard)

    def test_the_points_for_one_are_as_before(self):
        for row in prey.combat.table("MutatorDungeonConfData").values():
            if row.get("maxScore"):
                self.assertEqual(solo.points(None, row["maxScore"][0]), row["maxScore"][0] // 3)
        for row in hardprey.rows("MutatorHardcoreConfData").values():
            for most in row["highDifficultyMaxScore"]:
                self.assertEqual(solo.points(None, most), most // 3)

    def test_shield_of_a_rapid_fire_shinka(self):
        for number, left in ((1, 27), (2, 28.5), (3, 29)):
            shield = Mock(kind=shields.RAPID, now=30.0, full=30.0, spots={})
            with team(number), patch.object(shields.weaponry, "role", lambda weapon: None):
                shields.Shields.chip(Mock(), b"foe", shield, 100.0, "w1", {})
            self.assertAlmostEqual(shield.now, left)

    def test_mutated_shield(self):
        for number, left in ((1, 70), (2, 85), (3, 90)):
            game = Mock(hits={}, second={}, here={"shieldType": 1}, on={b"foe": [100.0, 100.0]})
            with team(number), patch.object(mutated, "card", lambda item: {"value": 10}), patch.object(mutated, "fits", lambda skill, kind: True):
                mutated.Mutated.strike(game, b"foe", 1)
            self.assertAlmostEqual(game.on[b"foe"][0], left)

    def test_leviathan(self):
        for number, harder in ((1, 0.5), (3, 0.7), (6, 1.0)):
            with team(number):
                self.assertAlmostEqual(leviathan.Leviathan.harder.fget(Mock(**{"lead.data": b"x"})), harder)
        self.assertEqual(leviathan.Leviathan.harder.fget(Mock(**{"lead.data": None})), 1.0)


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
