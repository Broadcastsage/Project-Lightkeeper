"""Checks server/lifts.py: a lift in a quest that brings the player from stop to stop. Offline, with a made-up level script."""
import os
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import gate  # noqa: E402,F401
import lifts  # noqa: E402
import platforms  # noqa: E402
import steps  # noqa: E402

QUEST = 210304
SPACE, SCRIPT, NAME, GOALS = lifts.LIFTS[QUEST][0]
STOPS = [[0.0, 100.0, 0.0], [0.0, 60.0, 0.0], [0.0, 20.0, 0.0]]
THINGS = {"lift": {"Type": "MovingPlatformEntity", "Edit": {"editName": NAME}, "MovingEnt": {
    "destPositions": [{"Property": {"pos": stop}} for stop in STOPS], "moveTotalTime": 40.0}, "Property": {"position": STOPS[0], "mapExportSize": [20.0, 3.0, 20.0]}}}
PANEL = {"panel": {"entityType": "InteractEntity", "position": [6.0, 100.5, 6.0]}}


class LiftTests(unittest.TestCase):
    def setUp(self):
        self.level = steps.level
        real = steps.level, steps.things, platforms.asyncio, platforms.time
        self.addCleanup(lambda: (setattr(steps, "level", real[0]), setattr(steps, "things", real[1]), setattr(platforms, "asyncio", real[2]),
                                 setattr(platforms, "time", real[3])))
        self.things, self.now, self.timers, self.over = THINGS, 0.0, [], []
        steps.level = lambda name: self.things if name == SCRIPT else {}
        steps.things = lambda reference: PANEL
        platforms.time = SimpleNamespace(monotonic=lambda: self.now)
        platforms.asyncio = SimpleNamespace(get_running_loop=lambda: SimpleNamespace(call_later=lambda *args: SimpleNamespace(cancel=lambda: None)))
        self.session = SimpleNamespace(
            crew=SimpleNamespace(here=lambda: [], down=False), avatar_id=b"me", position=(0.0, 100.0, 0.0), arrived=True, combat=SimpleNamespace(dead=False), story=[], step=-1, mission=0,
            trove=SimpleNamespace(goal=None), guids={b"lift": 7}, create_in_space=self.create, set_props=lambda *args: None, set_attr=lambda *args: None,
            entity_call=lambda *args, **more: None, call=lambda *args, **more: None, log=lambda *args: None, gets_somewhere=lambda: None)
        self.session.platforms = self.all = platforms.Platforms(self.session)
        self.quests = SimpleNamespace(session=self.session, work={}, parts=SimpleNamespace(put=lambda *args: None), here=lambda: SPACE, finish=lambda quest, node: self.over.append(node))

    def create(self, kind, props, place):
        self.made = kind, props["entityKey"], place
        return b"lift"

    def ride(self, idx):
        step = self.quests.work[QUEST] = steps.work(QUEST, {"Type": "TaskWaitEtsSignal", "Param": {"idx": idx}})(
            self.quests, QUEST, idx, {"Type": "TaskWaitEtsSignal", "Param": {"idx": idx}})
        step.later = lambda seconds, what: self.timers.append(what) or (seconds < 1 and what())
        step.begin()
        return step

    def go(self, seconds, step=None):
        for _ in range(round(seconds / platforms.STEP)):
            self.now += platforms.STEP
            self.all.tick()
            if step:
                step.tick(None, platforms.STEP)

    def test_from_stop_to_stop(self):
        lifts.place(self.quests, QUEST, [], 7)
        lift = self.all.all[b"lift"]
        self.assertEqual((self.made, lift.speed), (("MovingPlatformEntity", "lift", tuple(STOPS[0])), 2.0))
        self.all.get_on(b"lift", 0.0, 0.0, 0.0)
        self.go(5)
        self.assertEqual(lift.pos, tuple(STOPS[0]))  # nobody has pressed the button
        lifts.place(self.quests, QUEST, [7], 8)
        self.assertEqual(len(self.all.all), 1)  # still the same one
        step = self.ride(8)
        self.go(15, step)
        self.assertEqual((self.over, 60 < lift.pos[1] < 80, self.session.position[1] == lift.pos[1]), ([], True, True))
        self.go(10, step)
        self.assertEqual((self.over, lift.pos), ([8], tuple(STOPS[1])))
        lifts.place(self.quests, QUEST, [7, 8], 20)
        self.go(5)
        self.assertEqual(lift.at, 1)
        lifts.place(self.quests, QUEST, [7, 8, 20], 21)
        step = self.ride(21)
        self.go(25, step)
        self.assertEqual((self.over, lift.pos), ([8, 21], tuple(STOPS[2])))

    def test_the_floor_goes_when_he_is_on_the_lift(self):
        """Not before: he always has something to stand on, also while the lift is away or not there yet."""
        said = []
        self.quests.parts = SimpleNamespace(put=lambda *args: said.append(args))
        for done, idx in (([7], 8), ([7, 8, 20], 21)):
            lifts.place(self.quests, QUEST, done, idx)
            step = self.ride(idx)
            step.tick(None, platforms.STEP)
            self.assertEqual(said, [], idx)
            self.all.get_on(b"lift", 0.0, 0.0, 0.0)
            step.tick(None, platforms.STEP)
            self.assertEqual(said, [(QUEST, "ElevatorCube", 1)], idx)
            said.clear()
            self.all.get_off()

    def test_after_a_login(self):
        lifts.place(self.quests, QUEST, [7, 8], 9)
        self.assertEqual(self.made[2], tuple(STOPS[1]))
        panel = steps.work(QUEST, {"Type": "TaskInteract", "Param": {"idx": 20}})(self.quests, QUEST, "n", {"Type": "TaskInteract", "Param": {"idx": 20}})
        self.assertEqual(panel.targets()["panel"]["position"], [6.0, 60.5, 6.0])
        self.assertEqual(PANEL["panel"]["position"], [6.0, 100.5, 6.0])

    def test_it_waits_for_the_player_and_comes_back(self):
        self.session.position = 30.0, 100.0, 0.0
        lifts.place(self.quests, QUEST, [7], 8)
        step = self.ride(8)
        self.go(5, step)
        lift = self.all.all[b"lift"]
        self.assertEqual((lift.at, lift.to, self.over), (0, None, []))
        lift.at, lift.pos = 1, tuple(STOPS[1])
        self.session.position = 11.0, 100.0, 0.0
        self.go(25)
        self.assertEqual((lift.at, self.over), (0, []))

    def test_one_that_goes_alone(self):
        self.session.position = 300.0, 100.0, 0.0
        lifts.place(self.quests, QUEST, [7], 8)
        lift = self.all.all[b"lift"]
        self.go(25)
        self.assertEqual(lift.at, 0)
        lift.alone = True
        self.go(25)
        self.assertEqual(lift.at, 1)

    def test_stops(self):
        """Some level scripts name the first stop twice, some only the last one, some no time."""
        thing = {"Edit": {}, "Property": {"position": [1.0, 5.0, 1.0]}, "MovingEnt": {"destPositions": [{"Property": {"pos": [1.0, -9.0, 1.0]}}], "moveTotalTime": 2.0}}
        self.assertEqual(lifts.stops(thing), ([(1.0, 5.0, 1.0), (1.0, -9.0, 1.0)], 7.0))
        self.assertEqual(lifts.stops({**thing, "MovingEnt": {}}), ([(1.0, 5.0, 1.0)], None))

    def test_only_with_the_player_there(self):
        """The lift stands where it has to be: that he is as high somewhere else is not enough."""
        lifts.place(self.quests, QUEST, [7], 8)
        lift = self.all.all[b"lift"]
        lift.at, lift.pos = 1, tuple(STOPS[1])
        step = self.ride(8)
        for x, over in ((500.0, []), (14.0, []), (12.0, [8])):  # its edge is at 10
            self.session.position = (x, 60.0, 0.0)
            step.tick(None, platforms.STEP)
            self.assertEqual(self.over, over, x)

    def test_descent(self):
        quest, idx = lifts.DESCENT
        space, script, name, _ = lifts.LIFTS[quest][0]
        self.quests.here = lambda: space
        steps.level = lambda n: {"lift": {**THINGS["lift"], "Edit": {"editName": name}}} if n == script else {}
        lifts.place(self.quests, quest, [], idx)
        node = {"Type": "TaskWaitEtsSignal", "Param": {"idx": idx}}
        step = steps.work(quest, node)(self.quests, quest, idx, node)
        step.later = lambda delay, what: what()
        step.begin()
        step.tick(None, platforms.STEP)
        self.assertFalse(self.over)
        self.session.position = tuple(STOPS[1])
        self.session.combat.dead = True
        step.tick(None, platforms.STEP)
        self.assertFalse(self.over)
        self.session.combat.dead = False
        step.tick(None, platforms.STEP)
        step.tick(None, platforms.STEP)
        self.assertEqual(self.over, [idx])

    def test_pistons(self):
        for quest, (space, script) in lifts.PISTONS.items():
            self.all.leave()
            self.quests.here = lambda: space
            steps.level = lambda n: {"piston": {**THINGS["lift"], "Edit": {"editName": "跳跳乐移动平台1"}}, **THINGS} if n == script else {}
            lifts.place(self.quests, quest, [], 1)
            piston = self.all.all[b"lift"]
            lifts.place(self.quests, quest, [], 2)
            self.assertIs(self.all.all[b"lift"], piston)
            self.assertEqual(piston.key, "piston")
            self.assertTrue(piston.has((0.19, 101.0, -4.31)))
            self.assertFalse(piston.has((4.0, 101.0, 4.0)))
            self.assertFalse(piston.has((0.0, 110.0, 0.0)))
            self.go(14)
            self.assertTrue(60 < piston.pos[1] < 100)
            self.go(20)
            self.assertEqual((piston.at, piston.to), (1, 0))

    def test_mine_arena(self):
        self.quests.here = lambda: 602605
        arena = {str(i): {**THINGS["lift"], "Edit": {"editName": f"10Boss平台{i}"},
                         "MovingEnt": {"destPositions": [{"Property": {"pos": STOPS[1]}}], "moveTotalTime": 4.0}}
                 for i in range(1, 5)}
        steps.level = lambda n: arena if n == "JarenQuest02_2" else {}
        self.session.create_in_space = lambda kind, props, place: props["entityKey"].encode()
        self.session.guids = {key.encode(): int(key) for key in arena}
        lifts.place(self.quests, 20434, [], 501)
        self.assertFalse(self.all.all)
        lifts.place(self.quests, 20434, [], 601)
        self.assertEqual([p.at for p in self.all.all.values()], [1] * 4)
        self.go(7)
        lifts.place(self.quests, 20434, [601], 602)
        self.assertEqual([p.at for p in self.all.all.values()], [0] * 4)
        self.all.leave()
        lifts.place(self.quests, 20434, [601, 602], 603)
        self.assertEqual([p.at for p in self.all.all.values()], [0] * 4)

    def test_updrafts(self):
        """Each is there once, with what the client has to know, and again after a travel."""
        (quest, (space, script)), = lifts.UPDRAFTS.items()
        wind = {"Type": "ParabolaLauncherPad", "Edit": {"editName": "上升气流1"}, "Property": {"position": [0.0, 1.0, 0.0], "endPos": [0.0, 9.0, 0.0], "effectLevel": 3}}
        other = {**wind, "Edit": {"editName": "something else"}}
        steps.level = lambda name: {"wind": wind, "other": other} if name == script else {}
        made = []
        self.session.create_in_space = lambda kind, props, place: made.append((kind, props, place)) or b"wind"
        lifts.place(self.quests, quest, [], 301)
        self.assertEqual(made, [])  # another place
        self.quests.here = lambda: space
        for _ in range(2):
            lifts.place(self.quests, quest, [], 301)
        (kind, props, place), = made
        self.assertEqual((kind, props["entityKey"], props["endPos"], "effectLevel" in props, place), ("ParabolaLauncherPad", "wind", [0.0, 9.0, 0.0], False, [0.0, 1.0, 0.0]))
        self.all.leave()
        lifts.place(self.quests, quest, [], 301)
        self.assertEqual(len(made), 2)

    def test_every_lift_has_its_stops(self):
        """With the level scripts of the game, if they are there."""
        for quest, own in lifts.LIFTS.items():
            for _, script, name, goals in own:
                steps.level = self.level
                things, key = lifts.lift(script, name)
                if key:
                    self.assertGreater(len(lifts.stops(things[key])[0]), max(goals.values()), (quest, name))

    def test_elsewhere_and_without_the_level_script(self):
        self.quests.here = lambda: 1002
        lifts.place(self.quests, QUEST, [], 1)
        self.quests.here, self.things = (lambda: SPACE), {}
        lifts.place(self.quests, QUEST, [], 8)
        self.assertEqual(self.all.all, {})
        self.ride(8)
        self.assertEqual(len(self.timers), 1)  # it goes on by itself


if __name__ == "__main__":
    unittest.main()
