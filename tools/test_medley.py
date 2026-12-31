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
        self.assertEqual(self.match.momentum.shown[one], {medley.BAR: 68})
        self.match.killed(self.blue[0], one, "aw16t01", False)
        self.assertEqual(self.match.momentum.shown[one], {medley.BAR: 0, medley.MOMENTUM: 1})
        self.assertGreater(one.overshield.now, 0)
        self.match.killed(self.blue[0], one, "aw16t01", False)  # nothing new while it lasts
        self.assertEqual(self.match.momentum.full[one], 0)
        self.go(medley.LASTS + 0.5)
        self.assertIn(len(energy), (9, 10))
        self.assertNotIn(one, self.match.momentum.until)
        self.assertEqual(self.match.momentum.shown[one], {medley.BAR: 0, medley.MOMENTUM: 0})

    def test_who_leaves_loses_the_bar(self):
        self.begin()
        self.go(medley.film(MAP) + 0.2)
        guest, host = next(one for one in self.players if one is not self.a), self.a
        for one in guest, host:
            self.match.momentum.add(one, medley.KILL)
            self.assertEqual(self.match.momentum.shown[one][medley.BAR], 34)
        with test_ironbar.patch.object(guest, "set_attr") as told:
            guest.others.pvp.leave()
            self.go(0.3)
        self.assertIn(["BuffLite_syncBuffData", medley.BAR], [call.args[1] for call in told.call_args_list])
        self.assertEqual(list(self.match.momentum.shown), [host])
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
        self.assertEqual(self.match.momentum.full, {self.red[0]: medley.CAPTURE})
        self.red[0].combat.dead = True
        self.go(0.2)
        self.assertFalse(self.match.momentum.full)


del test_ironbar.IronBar
if __name__ == "__main__":
    unittest.main()
