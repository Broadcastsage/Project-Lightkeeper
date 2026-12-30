"""The ground that is gone during a conversation with cameras (Prologue.filming, docs/quests.md): python -I tools/test_film_falls.py. Needs your own
runtime/tables."""
import os
import sys
import unittest
from unittest.mock import patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import prologue  # noqa: E402

METRO, HERE = 100201, (-633.8, -17.6, 459.3)


class Falls(unittest.TestCase):
    def setUp(self):
        self.session = simfight.session()
        self.session.spaceno, self.session.position, self.session.yaw, self.session.arrived = METRO, HERE, 1.0, True
        self.moved, self.died = [], []
        self.session.teleport = self.teleport
        self.session.combat.die = lambda *args, **kwargs: self.died.append(args)
        self.now = 100.0
        clock = patch.object(prologue.time, "monotonic", lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)

    def teleport(self, place, yaw=0.0):
        self.moved.append((tuple(place), yaw))
        self.session.position, self.session.arrived = tuple(place), False

    def do(self, command):
        self.session.cs_State__Handle(self.session.avatar_id, command)

    def sink(self, down, aside=0.0):
        self.session.position = HERE[0] + aside, HERE[1] - down, HERE[2]

    def test_back_when_it_is_over(self):
        self.do(prologue.FILM)
        self.sink(29.0)
        self.session.combat.fall([0.0, 0.0, 0.0], 0.0)  # the zone below reports him
        self.do(prologue.FILM_OVER)
        self.assertEqual((self.moved, self.died), ([(HERE, 1.0)], []))

    def test_the_report_comes_late(self):
        self.do(prologue.FILM)
        self.sink(29.0)
        self.do(prologue.FILM_OVER)
        self.now += 2.0
        self.session.combat.fall([0.0, 0.0, 0.0], 0.0)
        self.assertEqual(self.died, [])

    def test_another_film_right_after_it(self):
        """It begins before he has arrived, and the floor goes again."""
        self.do(prologue.FILM)
        self.sink(29.0)
        self.do(prologue.FILM_OVER)
        self.do(prologue.FILM)
        self.now += 10.0
        self.session.arrived = True
        self.sink(29.0)
        self.session.combat.fall([0.0, 0.0, 0.0], 0.0)
        self.do(prologue.FILM_OVER)
        self.assertEqual((self.moved, self.died), ([(HERE, 1.0)] * 2, []))

    def test_he_has_only_begun_to_fall(self):
        """The film ends, and he falls on."""
        self.do(prologue.FILM)
        self.sink(1.0)
        self.do(prologue.FILM_OVER)
        self.assertEqual(self.moved, [])
        self.now += 0.5
        self.sink(5.0)
        self.session.gets_somewhere()
        self.now += 2.0
        self.session.combat.fall([0.0, 0.0, 0.0], 0.0)
        self.assertEqual((self.moved, self.died), ([(HERE, 1.0)], []))

    def test_another_one_while_he_falls(self):
        self.do(prologue.FILM)
        self.sink(29.0)
        self.do(prologue.FILM)
        self.do(prologue.FILM_OVER)
        self.assertEqual(self.moved, [(HERE, 1.0)])

    def test_he_jumps_down_after_it(self):
        self.do(prologue.FILM)
        self.do(prologue.FILM_OVER)
        self.now += 0.5
        self.sink(5.0)
        self.session.gets_somewhere()
        self.assertEqual(self.moved, [])

    def test_the_ground_stays(self):
        self.do(prologue.FILM)
        self.do(prologue.FILM_OVER)
        self.assertEqual(self.moved, [])

    def test_his_own_fall(self):
        """Before a film, long after it, and somewhere else he dies as ever."""
        for before in (lambda: None, lambda: (self.do(prologue.FILM), self.do(prologue.FILM_OVER), setattr(self, "now", self.now + 6.0)),
                       lambda: (self.do(prologue.FILM), self.sink(29.0, aside=40.0))):
            self.session.filmed, self.died[:] = None, []
            self.sink(0.0)
            before()
            self.session.combat.fall([0.0, 0.0, 0.0], 0.0)
            self.assertEqual(len(self.died), 1)

    def test_taken_elsewhere(self):
        self.do(prologue.FILM)
        self.session.spaceno = 100101
        self.sink(29.0)
        self.do(prologue.FILM_OVER)
        self.assertEqual(self.moved, [])


if __name__ == "__main__":
    unittest.main()
