"""Start the extra --all entries with prepared tables and levels. See docs/activities.md."""
import os
import sys
import unittest
from unittest.mock import Mock

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import test_activity_routes as routes
import activities
import strikes
import nine


class Extended(unittest.TestCase):
    def test_extra_starts(self):
        player = routes.player()
        solo = {number for number, _, _ in activities.routes(player)}
        entries = [row for row in activities.routes(player, True) if row[0] not in solo]
        if not entries:
            self.skipTest("Prepare levels for the extended list")
        for number, name, place in entries:
            with self.subTest(number=number, name=name, place=place):
                self.start(number)

    def start(self, number):
        session = routes.player()
        session.rewards.supply = Mock(return_value=[])
        session.avatar["teamLevel"] = 999
        run = session.strikes
        run.requested = number
        run.tick(0)
        if run.plan:
            list(run.plan)
        self.assertTrue(session.dungeon)
        if session.nine.tower:
            if nine.chaos(session.nine.tower):
                routes.Routes().chaos_hall(session.nine)
            else:
                routes.Routes().rooms(session.nine)
        elif run.gameplay:
            run.arrive()
            self.assertTrue(run.data)
            run.begin()
            if run.game and run.game.plan:
                next(run.game.plan, None)
            elif not run.course and not run.game:
                session.finish()
        else:
            self.assertTrue(session.story)
        if run.gameplay:
            session.enter_space = Mock()
            session.rewards.left = Mock()
            run.exit()
            self.assertEqual(session.enter_space.call_args.args[0], strikes.HAVEN)


if __name__ == "__main__":
    unittest.main()
