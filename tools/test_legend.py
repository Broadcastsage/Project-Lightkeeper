"""What a death costs in the Legendary Campaign (server/strikes.py). python -I tools/test_legend.py. Needs your own runtime/tables, see simfight.py."""
import os
import sys
import unittest
from unittest.mock import Mock

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import strikes  # noqa: E402

SURROUNDED = 1503101


class Revives(unittest.TestCase):
    def setUp(self):
        self.session = simfight.session()
        self.strikes = self.session.strikes
        self.strikes.gameplay, self.strikes.data = SURROUNDED, b"D" * 16
        self.strikes.revives, self.strikes.lost = strikes.REVIVES, Mock()
        self.session.step, self.session.hole = 4, None

    def die(self, killer=None):
        self.session.combat.killer = killer
        self.strikes.drop()

    def test_a_fall_costs_one(self):
        self.die()
        self.assertEqual(self.strikes.revives, strikes.REVIVES - 1)
        self.die(("enemy", 1))
        self.assertEqual(self.strikes.revives, strikes.REVIVES - 2)
        self.strikes.lost.assert_not_called()
        self.die()
        self.strikes.lost.assert_called_once_with()

    def test_no_ground(self):
        """The third fall in a step shows that the ground is missing: the falls there were free, the other deaths were not."""
        self.die(("enemy", 1))
        self.session.step = 5
        self.die()
        self.assertEqual(self.strikes.revives, 0)
        self.session.hole = (1.0, 2.0, 3.0)
        self.die()
        self.assertEqual(self.strikes.revives, 1)
        self.die()
        self.assertEqual(self.strikes.revives, 1)
        self.die(("enemy", 1))
        self.assertEqual(self.strikes.revives, 0)
        self.strikes.lost.assert_not_called()

    def test_falls_of_an_earlier_step_stay_paid(self):
        self.die()
        self.session.step, self.session.hole = 5, (1.0, 2.0, 3.0)
        self.die()
        self.assertEqual(self.strikes.revives, strikes.REVIVES - 1)

    def test_other_strikes(self):
        self.strikes.gameplay = 1300101
        self.die()
        self.assertEqual(self.strikes.revives, strikes.REVIVES)

    def test_below_the_floor(self):
        """Surrounded has no area where one dies: there the server sees that he is below the floor. It is a death too, in these missions only."""
        session, spot = self.session, ((1.0, 50.0, 3.0), 0.5)
        session.back, session.floor, session.step, session.fell = spot, 0.0, -1, -1e9
        session.combat.fall, session.teleport, session.feel_ground = Mock(), Mock(), Mock()
        session.comeback, session.arrived = Mock(return_value=spot), True
        session.position = 1.0, -5.0, 3.0
        session.gets_somewhere()
        session.combat.fall.assert_called_once_with(*spot)
        session.teleport.assert_not_called()
        self.strikes.gameplay = 1300101
        session.gets_somewhere()
        session.combat.fall.assert_called_once()
        session.teleport.assert_called_once_with(*spot)

    def falls(self, both):
        """Three falls in one step, and the revives after each. both: the game's own area for it reports each of them too."""
        session, found = self.session, []
        session.back, session.floor, session.step, session.fell = ((1.0, 50.0, 3.0), 0.5), 0.0, -1, -1e9
        session.mission, session.brought, session.falls, session.stood, session.apart = strikes.course(SURROUNDED), None, 0, [], False
        session.teleport, session.feel_ground, session.arrived = Mock(), Mock(), True
        for fall in range(3):
            session.position = 1.0, -5.0, 3.0
            session.gets_somewhere()
            self.assertTrue(session.combat.dead)
            if both:
                session.cs_ClientOfflineLogic__OnLeaveVolumeAfterTime(session.avatar_id, "", "")
            self.assertEqual(session.falls, fall + 1)
            found.append(self.strikes.revives)
            session.combat.dead, session.fell = False, -1e9
        return found

    def test_three_falls(self):
        """The third one shows that the ground is missing there: then all of them were free."""
        self.assertEqual(self.falls(both=False), [1, 0, 2])

    def test_one_fall_reported_twice(self):
        self.assertEqual(self.falls(both=True), [1, 0, 2])


class Weeks(unittest.TestCase):
    def test_the_last_ones_seen(self):
        """Dates of videos: Labyrinth on 2026-05-14, Surrounded on 2026-05-18, the day after the reset."""
        for week, mission in ((2940, 1508), (2941, 1503), (2942, 1508), (2943, 1503)):
            self.assertIn(mission, {page // 10 for page in strikes.of_the_week(week)})
        self.assertNotEqual(strikes.of_the_week(2941), strikes.of_the_week(2943))


if __name__ == "__main__":
    unittest.main()
