"""Quest steps with a point to hold (server/holds.py): made-up places, no game and no level scripts needed.

python -I tools/test_holds.py"""
import os
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "server"))
import gate  # noqa: E402, F401
import quests  # noqa: E402, F401
import contracts  # noqa: E402
import holds  # noqa: E402
import steps  # noqa: E402


def point(name, x):
    return {"Type": "OccupyPointPVE", "script": "S", "Edit": {"editName": name}, "Property": {"position": [x, 0.0, 0.0], "effectRadius": 5.5}}


THINGS = {"one": point("占领点1", 0.0), "two": point("占领点2", 100.0)}


class HoldTests(unittest.TestCase):
    def setUp(self):
        self.real, self.clock = (steps.level, holds.time), 1000.0
        steps.level = lambda script: THINGS
        holds.time = SimpleNamespace(time=lambda: self.clock, monotonic=lambda: self.clock)
        self.made, self.told, self.over, self.timers = [], {}, [], []
        self.session = SimpleNamespace(avatar_id=b"me", position=(50.0, 0.0, 0.0), combat=SimpleNamespace(dead=False), create_in_space=self.create,
                                       set_props=lambda eid, props: self.told.update(props), list_append=lambda *args: None,
                                       list_pop=lambda *args: None)

    def tearDown(self):
        steps.level, holds.time = self.real

    def create(self, kind, props, place):
        self.made.append((kind, props, place))
        return b"point"

    def step(self, idx):
        mine = SimpleNamespace(session=self.session, made={}, work={}, finish=lambda quest, node: self.over.append(node))
        node = {"Type": "TaskEtsVarCheck", "Param": {"idx": idx}}
        self.assertIs(steps.work(630013, node), holds.Hold)
        step = mine.work[630013] = holds.Hold(mine, 630013, "node", node)
        step.later = lambda seconds, what: self.timers.append(what)
        step.begin()
        return mine

    def wait(self, seconds, x):
        """He is there for so long. How long until the step is over, or None."""
        self.session.position = (x, 0.0, 0.0)
        for number in range(round(seconds * 10)):
            self.clock += 0.1
            self.timers.pop()()
            if self.over:
                return (number + 1) / 10
        return None

    def test_carts(self):
        vehicles = {str(i): {"Type": "MovingVehicleEntity", "Edit": {"editName": f"移动载具{i}"},
                             "Property": {"position": [0.0, 0.0, 0.0], "charid": "cart"},
                             "MovingEnt": {"destPositions": [{"Property": {"pos": [30.0, 0.0, 0.0]}}], "moveTotalTime": 15.0}}
                    for i in (1, 2)}
        steps.level = lambda name: {**THINGS, **vehicles}
        import platforms
        self.session.remove_entity = Mock()
        self.session.platforms = fleet = platforms.Platforms(self.session)
        self.session.guids = {b"point": 1}
        self.session.crew = SimpleNamespace(here=lambda: [])
        with patch("asyncio.get_running_loop") as loop:
            for idx, number, loaded in ((8, "1", True), (13, "2", False), (11, "2", True)):
                self.made.clear()
                step = self.step(idx).work[630013]
                kind, props, _ = self.made[1]
                self.assertEqual((kind, props["entityKey"]), ("MovingVehicleEntity", number))
                vehicle = fleet.all[b"point"]
                self.assertFalse(vehicle.has(vehicle.pos))
                self.assertIsNone(vehicle.to)
                step.done()
                step.leave()
                if loaded:
                    self.assertEqual(vehicle.to, 1)
                    delay, remove = loop.return_value.call_later.call_args.args
                    self.assertGreaterEqual(delay, 15)
                    fleet.advance(vehicle)
                    self.assertGreater(vehicle.pos[0], 0)
                    self.assertLess(vehicle.pos[0], 30)
                    for _ in range(round(16 / platforms.STEP)):
                        if vehicle.to is not None:
                            fleet.advance(vehicle)
                    self.assertEqual(vehicle.pos, (30, 0, 0))
                    remove()
                    fleet.all[b"point"] = object()
                    remove()  # a new area has a different entity
                    self.assertIn(b"point", fleet.all)
                    fleet.all.clear()
                self.session.remove_entity.assert_called_once()
                self.session.remove_entity.reset_mock()

    def test_the_first_one(self):
        mine = self.step(8)
        kind, props, place = self.made[0]
        self.assertEqual((kind, props["entityKey"], props["CProgress_point"], place[0]), ("OccupyPointPVE", "one", 0.0, 0.0))
        self.assertEqual(mine.made, {630013: [b"point"]})  # it goes with the step
        self.assertIsNone(self.wait(20, 50.0))  # too far away
        self.assertIsNone(self.wait(5, 1.0))
        self.assertEqual(self.told["statusCode"], contracts.OCCUPYING)
        self.assertIsNone(self.wait(20, 50.0))  # what he has stays
        self.assertAlmostEqual(self.wait(20, 1.0), holds.HOLD - 5, delta=0.3)
        self.assertEqual((self.over, self.told["statusCode"]), (["node"], contracts.FINISHED))

    def test_half_until_the_boss_comes(self):
        self.step(13)
        self.assertAlmostEqual(self.wait(20, 100.0), holds.HOLD / 2, delta=0.3)

    def test_the_rest(self):
        self.step(11)
        self.assertEqual((self.made[0][1]["entityKey"], self.made[0][1]["CProgress_point"]), ("two", 50.0))
        self.assertAlmostEqual(self.wait(20, 100.0), holds.HOLD / 2, delta=0.3)

    def test_not_when_he_is_dead(self):
        self.step(8)
        self.session.combat.dead = True
        self.assertIsNone(self.wait(20, 0.0))

    def occupy(self, number=48, **param):
        """A TaskOccupy of 10168, which three waves attack."""
        group = lambda name: {"Type": "BatchSpawn", "Edit": {"editName": name}, "Property": {"position": [20.0, 0.0, 0.0]}}
        things = {**THINGS, "far": group("内部刷怪-填充"), "b": group("中枢刷怪-狙击1N"), "a": group("中枢刷怪-近点队长1N"), "c": group("中枢刷怪-自爆2N")}
        steps.level = lambda script: things if script == "S" else {}
        self.came, self.told_degree = [], []
        self.session.spaceno = 0
        self.session.enemies = SimpleNamespace(groups=[], come=lambda name, prefabs, *more: self.came.append(prefabs))
        mine = SimpleNamespace(session=self.session, made={}, work={}, finish=lambda quest, node: self.over.append(node),
                               update=lambda quest: self.told_degree.append(step.custom()["TaskOccupy_degree"]))
        node = {"Type": "TaskOccupy", "Param": {"idx": number, "occupyDegree": 100, "target": {"name": "S", "entity": ["one"]}, **param}}
        self.assertIs(steps.work(10168, node), holds.Occupy)
        step = holds.Occupy(mine, 10168, "node", node)
        step.later = lambda seconds, what: self.timers.append(what)
        step.begin()
        return step

    def test_attacked(self):
        self.occupy()
        self.assertIsNone(self.wait(5, 50.0))
        self.assertEqual(self.came, [])  # nobody before he is there
        self.assertIsNone(self.wait(1, 0.0))
        self.assertEqual(len(self.came), 1)
        self.assertIsNone(self.wait(holds.LONG / 2, 0.0))
        self.assertEqual([len(who) for who in self.came], [1, 1, 2])
        self.assertAlmostEqual(self.wait(60, 0.0), holds.LONG / 2 - 1, delta=0.5)
        self.assertEqual((self.over, self.told_degree), (["node"], list(range(1, 100))))

    def test_a_fight_around_a_point(self):
        """The step only waits for a signal: the point and the waves are in holds.GUARDS."""
        (quest, idx), (script, name, _, waves) = next(iter(holds.GUARDS.items()))
        group = lambda name: {"Type": "BatchSpawn", "Edit": {"editName": name, "parent": "folder"}, "Property": {"position": [20.0, 0.0, 0.0]}}
        things = {"it": point(name, 0.0), "folder": {"Type": "EmptyEntity", "Edit": {"editName": "中枢刷怪集合"}, "Property": {}},
                  **{number: group(f"{number}手枪1N") for number in "01356"}}
        steps.level = lambda called: things if called == script else {}
        self.came = []
        self.session.enemies = SimpleNamespace(groups=[], come=lambda name, prefabs, *more: self.came.append(prefabs))
        mine = SimpleNamespace(session=self.session, made={}, work={}, finish=lambda quest, node: self.over.append(node), update=lambda quest: None)
        node = {"Type": "TaskWaitEtsSignal", "Param": {"idx": idx}}
        step = steps.work(quest, node)(mine, quest, "node", node)
        step.later = lambda seconds, what: self.timers.append(what)
        step.begin()
        self.assertAlmostEqual(self.wait(90, 0.0), holds.Guard.wave * len(waves), delta=0.5)
        self.assertEqual((self.over, len(self.came), step.custom()), (["node"], 5, {}))

    def test_nobody_attacks(self):
        self.occupy(number=1)
        self.assertAlmostEqual(self.wait(60, 0.0), holds.HOLD, delta=0.3)
        self.assertEqual(self.came, [])

    def test_a_part_is_enough(self):
        self.occupy(number=1, occupyDegree=50)
        self.assertAlmostEqual(self.wait(60, 0.0), holds.HOLD / 2, delta=0.3)

    def test_occupy_without_level_script(self):
        step = self.occupy(target={"name": "T", "entity": ["one"]})
        self.assertEqual((self.made, len(self.timers)), ([], 1))
        self.timers.pop()()
        self.assertEqual((self.over, step.degree), ([], steps.HOLD))  # as before: it counts by itself

    def test_without_level_script(self):
        steps.level = lambda script: {}
        self.step(8)
        self.assertEqual((self.made, len(self.timers)), ([], 1))  # as before: it goes on by itself


if __name__ == "__main__":
    unittest.main()
