"""Checks server/ghostact.py: the step in which the Ghost works on a machine. Offline, with a made-up level script."""
import os
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import gate  # noqa: E402,F401
import ghostact  # noqa: E402
import quests  # noqa: E402,F401
import steps  # noqa: E402

(QUEST, IDX), (SCRIPT, NAME) = next(iter(ghostact.ACTS.items()))


class GhostActTests(unittest.TestCase):
    def begin(self, things):
        real = steps.level
        self.addCleanup(lambda: setattr(steps, "level", real))
        steps.level = lambda name: things if name == SCRIPT else {}
        self.made, self.over, self.timers = [], [], []
        session = SimpleNamespace(create_in_space=lambda kind, props, place: self.made.append((kind, props, place)) or b"ghost")
        quests_ = SimpleNamespace(session=session, work={}, made={}, finish=lambda quest, node: self.over.append(node))
        node = {"Type": "TaskWaitEtsSignal", "Param": {"idx": IDX}}
        step = quests_.work[QUEST] = steps.work(QUEST, node)(quests_, QUEST, "node", node)
        step.later = lambda seconds, what: self.timers.append(what)
        step.begin()
        return quests_, step

    def test_the_ghost_works(self):
        thing = {"Type": "InteractGhostActEntity", "Edit": {"editName": NAME}, "Property": {"charid": "model", "position": [1.0, 2.0, 3.0]},
                 "Interact": {"durationMultiInteracts": 12.0, "radarHeight": 3.0}}
        quests_, step = self.begin({"other": {**thing, "Type": "Npc"}, "key": thing})
        (kind, props, place), = self.made
        self.assertEqual((kind, props["entityKey"], place), ("InteractGhostActEntity", "key", [1.0, 2.0, 3.0]))
        self.assertEqual((props["Interact_durationMultiInteracts"], "Interact_radarHeight" in props), (12.0, False))
        self.assertEqual((quests_.made[QUEST], self.over, self.timers), ([b"ghost"], [], []))
        step.used(b"ghost")
        self.assertEqual(self.over, ["node"])

    def test_without_the_level_script_it_goes_on(self):
        self.begin({})
        self.assertEqual((self.made, len(self.timers)), ([], 1))


if __name__ == "__main__":
    unittest.main()
