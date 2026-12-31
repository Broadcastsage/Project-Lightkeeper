"""Iron Medley (server/medley.py) without the game: python -I tools/test_medley.py. Needs your own runtime/tables and runtime/levels, see simfight.py."""
import datetime
import os
import sys
import unittest

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: tools/dis.py is not the dis of Python
import test_ironbar  # noqa: E402
import characters  # noqa: E402
import ironbar  # noqa: E402
import medley  # noqa: E402
import missions  # noqa: E402

CLONES, MAP = 1100601, 400220
TAG, TAG_MAP = 1100602, 400221


@unittest.skipUnless(missions.script(MAP), "needs the level scripts of the PvP maps")
class Clones(test_ironbar.IronBar):
    for name in [name for name in vars(test_ironbar.IronBar) if name.startswith("test_")]:
        locals()[name] = None  # only the players of that test

    def begin(self):
        change = test_ironbar.patch.object(medley, "time", ironbar.time)
        change.start()
        self.addCleanup(change.stop)
        for one in self.players:
            one.strikes.gameplay, one.dungeon = CLONES, MAP
        self.bar.begin(b"data")
        self.match = self.bar.match
        self.red, self.blue = (self.match.team[camp] for camp in self.match.camps)

    def test_clones(self):
        self.assertEqual(sorted(ironbar.maps(CLONES)), [400120, 400220])
        self.assertTrue(ironbar.maps(test_ironbar.IRON_BAR))
        day = datetime.date(2026, 12, 30)
        names = [medley.hero(MAP, day + datetime.timedelta(days=more)) for more in range(5)]
        self.assertEqual(sorted(names), ["h103", "h205", "h303", "h303", "h308"])
        self.assertTrue(set(names) <= set(characters.everybody()))
        self.assertIsNone(medley.hero(400201))

    def test_begins_after_the_film(self):
        self.begin()
        self.go(medley.film(MAP) - 0.5)  # the film still runs
        self.assertIsNone(self.match.game)
        self.go(1)
        self.assertTrue(self.match.game)

    def test_momentum(self):
        self.begin()
        self.go(medley.film(MAP) + 0.2)
        one, energy = self.red[0], []
        one.abilities.faster = energy.append
        for _ in range(2):
            self.match.killed(self.blue[0], one, "aw16t01", False)
        self.assertFalse(one.overshield.now)
        self.assertEqual(self.match.rules.shown[one], {medley.BAR: 68})
        self.match.killed(self.blue[0], one, "aw16t01", False)
        self.assertEqual(self.match.rules.shown[one], {medley.BAR: 0, medley.MOMENTUM: 1})
        self.assertGreater(one.overshield.now, 0)
        self.match.killed(self.blue[0], one, "aw16t01", False)  # nothing new while it lasts
        self.assertEqual(self.match.rules.full[one], 0)
        self.go(medley.LASTS + 0.5)
        self.assertIn(len(energy), (9, 10))
        self.assertNotIn(one, self.match.rules.until)
        self.assertEqual(self.match.rules.shown[one], {medley.BAR: 0, medley.MOMENTUM: 0})

    def test_who_leaves_loses_the_bar(self):
        self.begin()
        self.go(medley.film(MAP) + 0.2)
        guest, host = next(one for one in self.players if one is not self.a), self.a
        for one in guest, host:
            self.match.rules.add(one, medley.KILL)
            self.assertEqual(self.match.rules.shown[one][medley.BAR], 34)
        with test_ironbar.patch.object(guest, "set_attr") as told:
            guest.others.pvp.leave()
            self.go(0.3)
        self.assertIn(["BuffLite_syncBuffData", medley.BAR], [call.args[1] for call in told.call_args_list])
        self.assertEqual(list(self.match.rules.shown), [host])
        with test_ironbar.patch.object(host, "set_attr") as told:
            self.bar.leave()
        self.assertIn(["BuffLite_syncBuffData", medley.BAR], [call.args[1] for call in told.call_args_list])

    def test_a_zone_counts_for_those_in_it(self):
        self.begin()
        self.go(medley.film(MAP) + 0.2)
        _, spot = next(iter(ironbar.zones(MAP).values()))
        for one in self.players:
            one.position = 900.0, 0.0, 900.0
        self.red[0].position = tuple(spot)
        self.go(9)
        self.assertEqual(self.match.rules.full, {self.red[0]: medley.CAPTURE})
        self.red[0].combat.dead = True
        self.go(0.2)
        self.assertFalse(self.match.rules.full)

@unittest.skipUnless(missions.script(TAG_MAP), "needs the level scripts of the PvP maps")
class Tag(test_ironbar.IronBar):
    for name in [name for name in vars(test_ironbar.IronBar) if name.startswith("test_")]:
        locals()[name] = None

    def begin(self):
        change = test_ironbar.patch.object(medley, "time", ironbar.time)
        change.start()
        self.addCleanup(change.stop)
        for one in self.players:
            one.strikes.gameplay, one.dungeon = TAG, TAG_MAP
        self.bar.begin(b"data")
        self.match, self.rules = self.bar.match, self.bar.match.rules
        self.go(medley.film(TAG_MAP) + 0.2)

    def score(self, one):
        return self.match.game.points[self.match.side(one)]

    def test_maps(self):
        self.assertEqual(sorted(ironbar.maps(TAG)), [400121, 400221])
        self.assertEqual([len(medley.crowds(place)) for place in (400121, 400221)], [5, 5])
        for day in range(5):
            day = datetime.date(2026, 12, 30) + datetime.timedelta(days=day)
            self.assertNotIn(medley.anybody(TAG_MAP, "h105", day), (None, "h105"))
        self.assertTrue(medley.bound(TAG_MAP) and medley.bound(MAP))
        self.assertFalse(medley.bound(400201))

    def test_everybody_for_himself(self):
        self.begin()
        self.assertEqual(sorted(len(team) for team in self.match.team.values()), [0, 0, 1, 1, 1, 1] if len(self.players) == 4 else [1] * 6)
        self.assertFalse(self.match.game.zones)
        self.assertEqual(len(self.rules.sparks), medley.AT_ONCE)

    def test_somebody_else_after_a_death(self):
        self.begin()
        one = self.players[1]
        with test_ironbar.patch.object(one.characters, "lend") as lend:
            one.combat.dead = True
            self.go(medley.CHANGES - 0.5)
            lend.assert_not_called()
            self.go(3)
            lend.assert_called_once()
            self.assertNotEqual(lend.call_args.args[0], one.characters.role)
            one.combat.dead = False
            self.go(0.5)
            one.combat.dead = True
            self.go(2)
            self.assertEqual(lend.call_count, 2)

    def test_wanted(self):
        self.begin()
        one, other = self.players[:2]
        self.match.game.score(self.match.side(one), 3)
        self.go(1)
        self.assertIsNone(self.rules.wanted)
        self.go(self.match.seconds / 2)
        self.assertIs(self.rules.wanted, one)
        self.assertEqual((self.rules.shown[one][medley.WANTED], one.traits.favored("pace")), (1, medley.PACE))
        self.match.killed(one, other, None, False)
        self.assertEqual(self.score(other), 1 + medley.BOUNTY)
        one.combat.dead = True
        self.go(0.3)
        self.assertEqual((self.rules.shown[one][medley.WANTED], one.traits.favored("pace")), (0, 0))

    def test_nobody_is_wanted_with_as_many_points(self):
        self.begin()
        self.go(self.match.seconds / 2 + 1)
        self.assertIsNone(self.rules.wanted)

    def test_sparks(self):
        self.begin()
        one, (eid, (_, spot)) = self.players[0], next(iter(self.rules.sparks.items()))
        with test_ironbar.patch.object(one, "more_ammo") as ammo, test_ironbar.patch.object(one.abilities, "faster") as faster:
            one.position = tuple(spot)
            self.go(0.3)
            ammo.assert_called_once()
            faster.assert_called_once_with(medley.ENERGY)
        self.assertEqual((self.score(one), len(self.rules.sparks)), (medley.WORTH, medley.AT_ONCE - 1))
        self.assertNotIn(eid, self.rules.sparks)
        self.go(medley.AGAIN + 0.5)
        self.assertEqual(len(self.rules.sparks), medley.AT_ONCE)


del test_ironbar.IronBar


if __name__ == "__main__":
    unittest.main()
