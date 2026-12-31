"""Run with python -I tools/test_prey_mutators.py. No game data required."""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
with patch.dict(sys.modules, {name: Mock() for name in "combat gate ground missions".split()}):
    import prey

BIG, OTHER, SMALL = b"big", b"other", b"small"


class Mutators(unittest.TestCase):
    def setUp(self):
        self.now = 100.0
        for what in (patch.object(prey.time, "monotonic", lambda: self.now), patch.object(prey, "tier", lambda prefab: (1, prefab)),
                     patch.object(prey, "params", lambda mutator: {})):
            what.start()
            self.addCleanup(what.stop)
        self.session = session = Mock(monsters={}, full={}, places={})
        self.foes = {}
        session.enemies.find = self.foes.get
        session.enemies.alive = lambda: [foe for foe in self.foes.values() if session.monsters[foe.eid] > 0]
        session.enemies.come = self.spawn
        session.nine.gifts.near = lambda place, radius, but=None: [
            eid for eid, at in session.places.items() if eid != but and session.monsters[eid] > 0 and abs(at[0] - place[0]) <= radius]
        self.prey = prey.Prey(session)
        self.prey.running = True

    def add(self, eid, kind, x, hp=100.0):
        self.foes[eid] = Mock(eid=eid, prefab_id=kind, yaw=0.0)
        self.session.monsters[eid] = self.session.full[eid] = hp
        self.session.places[eid] = [x, 0, 0]
        return self.foes[eid]

    def spawn(self, name, prefabs, place, *rest):
        return Mock(members=[self.add(b"new%d" % len(self.foes), prefabs[0], place[0])])

    def after(self, seconds):
        """The time goes by, a tenth of a second at a time."""
        for _ in range(round(seconds * 10)):
            self.now += 0.1
            self.prey.tick(self.now)

    def pair(self):
        self.prey.chosen = [prey.BUDDIES]
        for foe in (self.add(BIG, "Elite", 0), self.add(SMALL, "Normal", 1), self.add(OTHER, "Elite", 2)):
            if foe.prefab_id != "Normal":
                self.prey.pair(foe)
        self.assertEqual(self.prey.pairs, {BIG: OTHER, OTHER: BIG})

    def die(self, eid):
        self.session.monsters[eid] = 0
        self.prey.ends(self.foes[eid])

    def test_web_and_slow_field(self):
        one = self.session
        one.crew.standing = lambda: [one]
        one.position = [2, 0, 0]
        self.add(SMALL, "Normal", 0)
        self.add(BIG, "Head", 10).pos = [10, 0, 0]
        self.prey.chosen = [3103]
        with patch.object(prey.random, "random", return_value=0.1):
            self.die(SMALL)
        self.after(0.9)
        one.set_attr.assert_not_called()
        self.after(0.2)
        self.assertEqual([c.args[-1] for c in one.set_attr.call_args_list], [-0.35] * 3)
        self.assertFalse(self.prey.webs)
        self.prey.chosen.append(3221)
        self.after(4)
        self.assertEqual(one.set_attr.call_count, 3)
        one.position = [1, 0, 0]
        self.after(0.1)
        self.assertEqual([c.args[-1] for c in one.set_attr.call_args_list][3:], [None] * 3)
        one.position = [3, 0, 0]
        self.after(0.1)
        self.prey.calm()
        self.assertEqual(one.set_attr.call_count, 12)
        self.assertFalse(self.prey.slowed)

    def test_web_expires(self):
        self.session.crew.standing = lambda: []
        self.add(SMALL, "Normal", 0)
        self.add(BIG, "Elite", 0)
        self.prey.chosen = [3212]
        with patch.object(prey.random, "random", return_value=0.1):
            self.die(BIG)
            self.assertFalse(self.prey.webs)
            self.die(SMALL)
        self.after(9.1)
        self.session.remove_entity.assert_called_once()
        self.assertFalse(self.prey.webs)

    def test_buddy_comes_back(self):
        self.pair()
        self.die(BIG)
        self.after(7.5)
        self.assertEqual(len(self.foes), 3)
        self.after(1)
        new, = self.prey.risen
        self.assertEqual(self.session.monsters[new], 50)
        self.assertEqual((self.prey.pairs[new], self.prey.pairs[OTHER]), (OTHER, new))
        self.die(OTHER)  # now it is the other one that comes back
        self.after(9)
        self.assertEqual(len(self.prey.risen), 2)

    def test_buddies_both_beaten(self):
        self.pair()
        self.die(BIG)
        self.after(5)
        self.die(OTHER)
        self.after(20)
        self.assertEqual((len(self.foes), self.prey.risen), (3, set()))

    def test_no_points_twice(self):
        self.prey.score, foe = 10, self.add(BIG, "Elite", 0)
        self.prey.risen.add(BIG)
        self.prey.killed(foe, False, None)
        self.assertEqual(self.prey.score, 10)

    def test_reconstruction(self):
        self.prey.chosen = [prey.REBUILT]
        big, small = self.add(BIG, "Elite", 0), self.add(SMALL, "Normal", 50)
        self.assertEqual(self.prey.fatal(SMALL, small, 100, 500), 500)
        self.assertEqual(self.prey.fatal(BIG, big, 100, 40), 40)
        self.assertEqual(self.prey.fatal(BIG, big, 100, 500), 99)
        self.session.monsters[BIG] = 1.0
        self.after(3)
        self.assertEqual((self.prey.taken(BIG, big, 80, False, "gun"), self.prey.fatal(BIG, big, 20, 80)), (0, 0))
        self.after(4.2)
        self.assertAlmostEqual(self.session.monsters[BIG], 51)
        self.assertEqual(self.prey.fatal(BIG, big, 51, 500), 500)  # only once

    def test_safeguard(self):
        self.prey.chosen = [prey.SAFEGUARD]
        big, small, far = self.add(BIG, "Elite", 0), self.add(SMALL, "Normal", 4), self.add(OTHER, "Normal", 6)
        hits = [self.prey.taken(foe.eid, foe, 10, False, "gun") for foe in (big, small, far)]
        self.assertEqual(hits, [10, 0, 10])
        self.session.monsters[BIG] = 0
        self.assertEqual(self.prey.taken(SMALL, small, 10, False, "gun"), 10)

    def test_weak_spots(self):
        foe = self.add(SMALL, "Normal", 0)
        for mutator, weak, rest in ((prey.HELMET, 47, 130), (prey.SWEET, 150, 50)):
            self.prey.chosen = [mutator]
            self.assertAlmostEqual(self.prey.taken(SMALL, foe, 100, True, "gun"), weak)
            self.assertAlmostEqual(self.prey.taken(SMALL, foe, 100, False, "gun"), rest)


if __name__ == "__main__":
    unittest.main()
