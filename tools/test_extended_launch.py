"""Start the extra --all entries with prepared tables and levels. See docs/activities.md."""
import asyncio
import os
import sys
import unittest
from unittest.mock import Mock, patch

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
            elif not run.game:
                if run.course:
                    self.assertEqual(session.dungeon, 300301)
                    asyncio.run(self.pit(session))
                else:
                    self.assertTrue(session.story)
                    asyncio.run(routes.Routes().clear_course(session))
                self.assertTrue(run.done)
                self.assertEqual(sum(call.args[0] == "Dungeon.Succeed" for call in session.entity_call.call_args_list), 1)
        else:
            self.assertTrue(session.story)
        if run.gameplay:
            session.enter_space = Mock()
            session.rewards.left = Mock()
            run.exit()
            self.assertEqual(session.enter_space.call_args.args[0], strikes.HAVEN)

    async def pit(self, session):
        """Use the strike clock, area triggers, orb interactions and final boss instead of the mission planner."""
        run = session.strikes
        steps = run.course["steps"]
        session.rewards.leave = Mock()
        session.later = Mock()
        run.smash = Mock(wraps=run.smash)
        run.guards = Mock(wraps=run.guards)
        visited, start = set(), run.since
        for second in range(300):
            if run.done:
                break
            visited.add(run.step)
            step = steps[run.step]
            trigger = next((when for when, *_ in run.events if isinstance(when, str)), step.get("go"))
            if trigger:
                session.position = run.level.position(trigger)
            session.arrived = session.settled = True
            with patch("strikes.time.monotonic", return_value=start + second):
                run.tick(start + second)
            for enemy in session.enemies.alive():
                if not enemy.immune:
                    session.damage(enemy.eid, {}, 1e9)
            for name, (terminal, *_) in list(run.orbs.items()):
                session.position = run.level.position(name)
                run.use(run.things[name])
                self.assertEqual(run.carried, name)
                session.position = run.level.position(terminal)
                run.use(run.things[terminal])
                self.assertFalse(run.carried)
            if run.boss and not run.boss.enemy.immune and run.boss.health:
                eid = run.boss.enemy.eid
                # Cross one health threshold at a time so the floor and both guard rings have to play.
                if run.boss.health > run.boss.SMASHED or run.smash.called and run.boss.health > run.boss.RINGS or run.guards.called:
                    session.damage(eid, {}, session.full[eid] * 0.4)
        run.smash.assert_called_once()
        run.guards.assert_called_once()
        self.assertEqual(visited, set(range(len(steps))))
        self.assertEqual(run.filled, 2)
        self.assertTrue(run.done)


if __name__ == "__main__":
    unittest.main()
