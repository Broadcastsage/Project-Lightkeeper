"""Rides against the clock (server/rides.py): a made-up course, no game and no level scripts needed.

python -I tools/test_rides.py"""
import os
import sys
from types import SimpleNamespace
import unittest

sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "server"))
import gate  # noqa: E402, F401
import quests  # noqa: E402
import rides  # noqa: E402
import steps  # noqa: E402

QUEST = 1


def thing(kind, name, x, effect=""):
    return {"Type": kind, "script": "Course", "Edit": {"editName": name, "localDirection": [0.0, 90.0, 0.0]},
            "Property": {"position": [x, 0.0, 0.0], "sceneEffectIDStr": effect}}


COURSE = {"r2": thing("SpaceRadar", "检查点2", 100.0), "r1": thing("SpaceRadar", "检查点1", 50.0), "r3": thing("SpaceRadar", "终点", 150.0),
          "e1": thing("SceneEffect", "场景特效1", 50.0, "ring"), "a1": thing("SceneEffect", "箭头特效1", 50.0, "arrow"),
          "e2": thing("SceneEffect", "检查点特效2", 100.0, "ring"), "e3": thing("SceneEffect", "终点特效", 150.0, "ring"),
          "other": thing("SpaceRadar", "复活点", 0.0)}


def node(points=3, limit=40):
    return {"Type": "TaskEntityAttrCheck", "Param": {"idx": 4, "bb_key": "num", "bb_ets": "Course", "cmpValue": points, "timeLimit": limit},
            "Output": {"__out__": ["won"], "__fail__": ["lost"]}}


class RideTests(unittest.TestCase):
    def setUp(self):
        self.real, self.clock = (steps.level, rides.time), [1000.0]
        steps.level = lambda script: COURSE if script == "Course" else {}
        rides.time = SimpleNamespace(time=lambda: self.clock[0], monotonic=lambda: self.clock[0])
        self.guids, self.number, self.ended = {}, 0, []
        self.session = SimpleNamespace(position=(0.0, 0.0, 0.0), guids=self.guids, create_in_space=self.create, remove_entity=self.guids.pop,
                                       log=lambda text: None)
        self.quests = SimpleNamespace(session=self.session, made={}, work={}, update=lambda quest: None,
                                      finish=lambda quest, node_id, failed=False: self.ended.append(failed))

    def tearDown(self):
        steps.level, rides.time = self.real

    def create(self, kind, props, place):
        self.number += 1
        self.guids[self.number] = props["entityKey"]
        return self.number

    def ride(self, **changes):
        ride = rides.Ride(self.quests, QUEST, "step", node(**changes))
        ride.later = lambda seconds, what: None
        ride.begin()
        return ride

    def to(self, ride, x, y=0.0, z=0.0, seconds=0.1):
        self.clock[0] += seconds
        self.session.position = (x, y, z)
        ride.look()

    def shown(self):
        return sorted(self.guids.values())

    def test_course(self):
        self.assertEqual([place[0] for place, _ in rides.course(node())], [50.0, 100.0, 150.0])
        self.assertEqual([sorted(keys) for _, keys in rides.course(node())], [["a1", "e1"], ["e2"], ["e3"]])
        self.assertEqual(rides.course(node(points=4)), [])

    def test_the_whole_course(self):
        ride = self.ride()
        self.assertEqual((self.shown(), ride.custom()), (["a1", "e1"], {"TaskEntityAttrCheck_v": 0, "st": 1000}))
        self.to(ride, 45.0)
        self.assertEqual((self.shown(), ride.custom()["TaskEntityAttrCheck_v"]), (["e2"], 1))
        self.to(ride, 95.0)
        self.assertEqual((self.shown(), self.ended), (["e3"], []))
        self.to(ride, 150.0)
        self.assertEqual((self.shown(), self.ended, ride.custom()["TaskEntityAttrCheck_v"]), ([], [False], 3))

    def test_between_two_looks(self):
        ride = self.ride()
        self.to(ride, 80.0)  # through the first one, and well past it
        self.assertEqual(ride.count, 1)

    def test_only_the_next_one_counts(self):
        ride = self.ride()
        self.to(ride, 0.0, z=60.0)
        self.to(ride, 100.0, z=60.0)
        self.to(ride, 100.0)
        self.assertEqual(ride.count, 0)
        self.to(ride, 50.0, y=40.0)  # far above it
        self.assertEqual(ride.count, 0)

    def test_too_slow(self):
        ride = self.ride()
        self.to(ride, 50.0)
        self.to(ride, 60.0, seconds=39.0)
        self.assertEqual(self.ended, [])
        self.to(ride, 60.0, seconds=1.0)
        self.assertEqual(self.ended, [True])

    def test_the_last_moment_counts(self):
        ride = self.ride(limit=1)
        self.to(ride, 50.0)
        self.to(ride, 100.0)
        self.to(ride, 150.0, seconds=0.8)
        self.assertEqual(self.ended, [False])

    def test_too_late_at_the_finish(self):
        ride = self.ride(limit=1)
        self.to(ride, 50.0)
        self.to(ride, 100.0)
        self.to(ride, 150.0, seconds=1.8)  # the time has been over for a second
        self.assertEqual((self.ended, ride.count), ([True], 2))

    def test_the_last_look_is_at_the_end(self):
        ride, waits = self.ride(limit=1), []
        ride.later = lambda seconds, what: waits.append(seconds)
        self.to(ride, 10.0, seconds=0.5)
        self.to(ride, 20.0, seconds=0.46)
        self.assertEqual([round(wait, 3) for wait in waits], [0.1, 0.04])


class WayTests(unittest.TestCase):
    """The quest goes on in another way after a failure."""

    def setUp(self):
        self.real = quests.script, quests.flip
        end = {"Type": "TaskFinishNode", "Param": {}, "Output": {}}
        ride = node()
        ride["Param"]["reward"] = [7]
        quests.script = lambda quest: {"NodeData": {"step": ride, "won": end, "lost": {"Type": "TaskDelay", "Param": {"idx": 6}, "Output": {}}}}
        quests.flip = lambda *args, **more: None
        self.given, self.saved = [], {"node": "step", "done": [4]}
        self.me = SimpleNamespace(active=lambda: {str(QUEST): self.saved}, node=lambda quest: quests.script(quest)["NodeData"][self.saved["node"]],
                                  switches=lambda: {}, session=SimpleNamespace(
                                      handbook=SimpleNamespace(check=lambda: None), rewards=SimpleNamespace(give=lambda *what: self.given.append(what))))

    def tearDown(self):
        quests.script, quests.flip = self.real

    def test_failed(self):
        self.saved["done"] = []
        quests.Quests.leave_node(self.me, QUEST, failed=True)
        self.assertEqual((self.saved, self.given), ({"node": "lost", "done": []}, []))

    def test_done_once(self):
        quests.Quests.leave_node(self.me, QUEST)
        self.assertEqual((self.saved, self.given), ({"node": "won", "done": [4]}, [(7,)]))


if __name__ == "__main__":
    unittest.main()
