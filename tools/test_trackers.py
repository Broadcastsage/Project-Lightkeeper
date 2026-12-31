"""Steps in which the player follows a tracking device (server/trackers.py): made-up quests, no game and no level scripts needed.

python -I tools/test_trackers.py"""
import os
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "server"))
import gate  # noqa: E402, F401
import quests  # noqa: E402
import steps  # noqa: E402
import trackers  # noqa: E402

SCRIPT = "JSM_Rumor_Mission_Arrow_1"
WAY = [[float(x), 0.0, 0.0] for x in (0, 10, 20, 30, 40)]
THINGS = {
    "guide": {"Type": "DynamicGuideEntity", "Edit": {}, "Property": {"position": WAY[0], "activeDistance": 5.0, "curveMotionSpeed": 8.0}},
    "path": {"Type": "MonsterAIPath", "Edit": {}, "Property": {"nodeList": [{"Property": {"node": point}} for point in WAY]}},
    "foe": {"Type": "BatchSpawn", "Edit": {}, "Property": {"position": [21.0, 0.0, 3.0]}}}


def follow(idx, then, name=SCRIPT):
    return {"Type": "TaskWaitEtsSignal", "Param": {"idx": idx, "wait_ets": [{"name": name, "entity": ["signal"]}]}, "Output": {"__out__": [then]}}


FIGHT = {"Type": "TaskKillMonster", "Param": {"idx": 3, "entSpawn": {"name": SCRIPT, "entity": ["foe"]}}, "Output": {"__out__": ["second"]}}
END = {"Type": "TaskFinishNode", "Param": {}, "Output": {}}
ONE = {"first": follow(2, "fight"), "fight": {**FIGHT, "Output": {"__out__": ["end"]}}, "end": END}
TWO = {"first": follow(2, "fight"), "fight": FIGHT, "second": follow(4, "end"), "end": END}


class TrailTests(unittest.TestCase):
    def test_trail_destinations(self):
        import math
        if not all(steps.level(script) for script, _ in trackers.TRAILS.values()):
            self.skipTest("Prepare quest levels first")
        for quest, idx in trackers.TRAILS:
            with self.subTest(quest=quest, idx=idx):
                owner = SimpleNamespace(session=SimpleNamespace(create_in_space=lambda *args: args), made={})
                trackers.trail(owner, quest, idx)
                (kind, props, start), = owner.made[quest]
                node = next(n for n in quests.script(quest)["NodeData"].values() if n["Param"].get("idx") == idx)
                points = props["groupSingleTrackList"]
                self.assertEqual((kind, start), ("OfflineDynamicTrack", points[0]["pos"]))
                self.assertLess(math.dist(points[-1]["pos"], steps.spot(node["Param"])), 11)

    def test_rejoining_a_later_leg(self):
        data = [{"Property": {"pos": [n, 0, 0], "yaw": 0.0}} for n in range(15)]
        thing = {"Type": "OfflineDynamicTrack", "Edit": {"editName": "3-4_追踪痕迹"},
                 "Property": {"groupSingleTrackList": data, "pointNextEffectID": "light"}}
        made = []
        owner = SimpleNamespace(session=SimpleNamespace(create_in_space=lambda *args: made.append(args) or b"trail"), made={})
        with patch.object(steps, "level", return_value={"path": thing}):
            trackers.trail(owner, 20414, 304)
            self.assertFalse(made)
            trackers.trail(owner, 20414, 306)
        (kind, props, position), = made
        self.assertEqual((kind, position, props["pointNextEffectID"]), ("OfflineDynamicTrack", [5, 0, 0], "light"))
        self.assertEqual(props["groupSingleTrackList"], [item["Property"] for item in data[5:9]])
        self.assertEqual(owner.made, {20414: [b"trail"]})
        self.assertEqual(len(thing["Property"]["groupSingleTrackList"]), 15)
        with patch.object(steps, "level", return_value={}):
            trackers.trail(owner, 20414, 307)
        self.assertEqual(len(made), 1)


class TrackerTests(unittest.TestCase):
    def setUp(self):
        self.real = steps.level, quests.script
        steps.level = lambda name: THINGS if name == SCRIPT else {}
        self.made, self.told, self.over, self.timers = [], [], [], []
        self.session = SimpleNamespace(avatar_id=b"me", create_in_space=self.create, log=lambda text: None,
                                       set_props=lambda eid, props: self.told.append((eid, props)),
                                       set_attr=lambda eid, path, value: self.told.append((eid, path, value)))

    def tearDown(self):
        steps.level, quests.script = self.real

    def create(self, kind, props, place):
        self.made.append((kind, props, place))
        return b"tracker"

    def step(self, nodes, key):
        quests.script = lambda quest: {"NodeData": nodes}
        mine = SimpleNamespace(session=self.session, made={}, work={}, nodes=lambda quest: nodes, finish=lambda quest, node: self.over.append(node))
        step = mine.work[1] = trackers.Follow(mine, 1, key, nodes[key])
        step.later = lambda seconds, what: self.timers.append(what)
        step.begin()
        return mine, step

    def test_the_whole_way(self):
        self.assertEqual(trackers.parts(ONE, "first", THINGS), WAY)

    def test_a_fight_halfway(self):
        self.assertEqual(trackers.parts(TWO, "first", THINGS), WAY[:3])
        self.assertEqual(trackers.parts(TWO, "second", THINGS), WAY[2:])

    def test_it_flies_and_arrives(self):
        mine, _ = self.step(ONE, "first")
        kind, props, place = self.made[0]
        self.assertEqual((kind, place, props["Hosting_hostingAvtID"], props["activeDistance"]), ("DynamicGuideEntity", WAY[0], "me", 5.0))
        self.assertEqual(mine.made, {1: [b"tracker"]})  # it goes with the step
        self.timers.pop()()
        self.assertEqual(self.told[-1], (b"tracker", ["Hosting_hostingData", "route"], WAY))
        session = SimpleNamespace(quests=mine)
        quests.Handlers.cs_FinishCurveMotionPath(session, b"another")
        self.assertEqual(self.over, [])
        quests.Handlers.cs_FinishCurveMotionPath(session, b"tracker")
        self.assertEqual(self.over, ["first"])

    def test_one_of_several(self):
        named = lambda name, thing: {**thing, "Edit": {"editName": name}}
        many = {"another": named("another", THINGS["guide"]), "cart": named("[G]矿车", THINGS["guide"]), "wrong": named("wrong", THINGS["path"]),
                "path": named("第一段矿车路径", {**THINGS["path"], "Property": {"nodeList": [{"Property": {"node": point}} for point in WAY[3:]]}})}
        steps.level = lambda name: many if name == "RossiQuest03" else {}
        nodes = {"first": follow(20, "end", "RossiQuest03"), "end": END}
        mine = SimpleNamespace(session=self.session, made={}, work={}, finish=lambda quest, node: self.over.append(node))
        quests.script = lambda quest: {"NodeData": nodes}
        step = trackers.Follow(mine, 20713, "first", nodes["first"])
        step.later = lambda seconds, what: what()
        step.begin()
        self.assertEqual((self.made[0][1]["entityKey"], self.made[0][1]["charid"]), ("cart", trackers.CART))
        self.assertEqual(self.told[-1][2], WAY[3:])

    def test_a_way_that_first_goes_to_the_cart(self):
        points = [[90.0, 0.0, 0.0], [40.0, 0.0, 0.0], [1.0, 0.0, 0.0], [50.0, 0.0, 0.0], [95.0, 0.0, 0.0]]
        guide = {**THINGS["guide"], "Edit": {"editName": "矿车"}, "Property": {**THINGS["guide"]["Property"], "position": [0.0, 0.0, 0.0]}}
        steps.level = lambda name: {"cart": guide, "path": {
            "Type": "MonsterAIPath", "Edit": {"editName": "矿车路径"}, "Property": {"nodeList": [{"Property": {"node": point}} for point in points]}}}
        nodes = {"first": follow(13, "end", "MaruQuest01"), "end": END}
        quests.script = lambda quest: {"NodeData": nodes}
        step = trackers.Follow(SimpleNamespace(session=self.session, made={}, work={}), 210402, "first", nodes["first"])
        step.later = lambda seconds, what: what()
        step.begin()
        self.assertEqual((self.made[0][2], self.told[-1][2]), (points[2], points[2:]))

    def test_a_way_without_a_guide(self):
        steps.level = lambda name: {"path": {**THINGS["path"], "Edit": {"editName": "第一段矿车路径"}}}
        nodes = {"first": follow(20, "end", "RossiQuest03"), "end": END}
        quests.script = lambda quest: {"NodeData": nodes}
        step = trackers.Follow(SimpleNamespace(session=self.session, made={}, work={}), 20713, "first", nodes["first"])
        step.later = lambda seconds, what: self.timers.append(what)
        step.begin()
        self.assertEqual((self.made, len(self.timers)), ([], 1))  # it goes on by itself

    def test_cart_arrival(self):
        for callback in (True, False):
            self.over.clear()
            mine = SimpleNamespace(session=self.session, made={}, work={}, finish=lambda quest, node: self.over.append(node))
            node = follow(7, "end", "RossiQuest03")
            quests.script = lambda quest: {"NodeData": {"first": node}}
            work = mine.work[20713] = steps.work(20713, node)(mine, 20713, "first", node)
            work.later = lambda seconds, what: self.timers.append(what)
            with patch.object(trackers, "escort", return_value=WAY):
                work.begin()
            self.timers.pop()()
            self.assertEqual(self.made[-1][1]["charid"], trackers.CART)
            self.assertEqual(self.told[-1], (b"tracker", ["Hosting_hostingData", "route"], WAY))
            work.tick(WAY[1], 0.1)
            work.arrived(b"another")
            self.assertFalse(self.over)
            if callback:
                work.arrived(b"tracker")
            work.tick(WAY[-1], 0.1)
            work.arrived(b"tracker")
            for timer in self.timers:
                timer()
            self.timers.clear()
            self.assertEqual(self.over, ["first"])

    def test_other_signals(self):
        mine, step = self.step({"first": follow(2, "end", "PQDataCenter"), "end": END}, "first")
        self.assertEqual((self.made, len(self.timers)), ([], 1))  # as before: it goes on by itself
        quests.Handlers.cs_FinishCurveMotionPath(SimpleNamespace(quests=mine), b"tracker")
        self.assertEqual(self.over, [])


if __name__ == "__main__":
    unittest.main()
