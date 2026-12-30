"""Checks server/pictures.py: a picture of two halves in a quest step. Offline, with a made-up level script."""
import os
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import gate  # noqa: E402
import pictures  # noqa: E402
import steps  # noqa: E402

SCRIPT, NAME, STAND = pictures.PICTURES[20812, 31]
THINGS = {
    "whole": {"Type": "SceneEffectJigsawPuzzleEntity", "Edit": {"editName": NAME}, "Property": {
        "position": [1.0, 2.0, 3.0], "leftEff": "left", "rightEff": "right", "maxLimit": 15.0, "finishEffect": "e1", "unused": ""}},
    "left": {"Type": "SceneModelEffect", "Edit": {"editName": "a", "localDirection": [0.0, 90.0, 0.0]}, "Property": {"position": [2.0, 2.0, 3.0], "charid": "s1"}},
    "right": {"Type": "SceneModelEffect", "Edit": {"editName": "b"}, "Property": {"position": [4.0, 2.0, 3.0], "charid": "s1"}},
    "stand": {"Type": "SceneModelEffect", "Edit": {"editName": STAND}, "Property": {"position": [0.0, 2.0, 3.0], "charid": "s2"}},
    "other": {"Type": "SceneModelEffect", "Edit": {"editName": "c"}, "Property": {"position": [9.0, 2.0, 3.0]}}}


class PictureTests(unittest.TestCase):
    def begin(self, things):
        real, steps.level = steps.level, lambda name: things if name == SCRIPT else {}
        self.addCleanup(setattr, steps, "level", real)
        self.made, self.told, self.over, self.timers = [], [], [], []
        session = SimpleNamespace(set_props=lambda eid, props: self.told.append((eid, props)), acts=SimpleNamespace(solve=lambda eid: None),
                                  create_in_space=lambda kind, props, place: self.made.append((kind, props, place)) or props["entityKey"].encode())
        session.crew = SimpleNamespace(lead=session)
        mine = SimpleNamespace(session=session, made={}, work={}, finish=lambda quest, node: self.over.append(node))
        session.quests = mine
        node = {"Type": "TaskWaitEtsSignal", "Param": {"idx": 31}}
        self.assertIs(steps.work(20812, node), pictures.Look)
        step = mine.work[20812] = pictures.Look(mine, 20812, "node", node)
        step.later = lambda seconds, what: self.timers.append((seconds, what))
        step.begin()
        return session, mine

    def test_he_finds_the_spot(self):
        session, mine = self.begin(THINGS)
        self.assertEqual([props["entityKey"] for _, props, _ in self.made], ["stand", "left", "right", "whole"])
        kind, props, place = self.made[-1]
        self.assertEqual((kind, place, props["leftEff"], props["isFinish"], props["belongEtsName"]),
                         ("SceneEffectJigsawPuzzleEntity", [1.0, 2.0, 3.0], "left", False, SCRIPT))
        self.assertFalse({"unused", "position"} & set(props))
        self.assertEqual(self.made[1][1]["rotation"], [0.0, 90.0, 0.0])
        self.assertEqual(len(mine.made[20812]), 4)  # they go with the step
        gate.GateSession.cs_Finish(session, b"left")
        self.assertEqual((self.told, self.timers), ([], []))
        gate.GateSession.cs_Finish(session, b"whole")
        gate.GateSession.cs_Finish(session, b"whole")  # the client may say it twice
        self.assertEqual((self.told, len(self.timers), self.over), ([(b"whole", {"isFinish": True})], 1, []))
        self.timers[0][1]()
        self.assertEqual(self.over, ["node"])

    def test_without_the_level_script(self):
        for things in {}, {key: thing for key, thing in THINGS.items() if key != "right"}:
            self.begin(things)
            self.assertEqual((self.made, len(self.timers)), ([], 1))  # it goes on by itself


if __name__ == "__main__":
    unittest.main()
