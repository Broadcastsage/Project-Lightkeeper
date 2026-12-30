"""Checks server/hacking.py: a quest step with a terminal to crack. Offline, with a made-up level script."""
import os
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import gate  # noqa: E402
import hacking  # noqa: E402
import steps  # noqa: E402

SCRIPT, NAME, PUZZLES = hacking.HACKS[10168, 22]
THINGS = {"last": {"Type": "MiniGameEntity", "Edit": {"editName": NAME}, "Property": {"position": [1.0, 2.0, 3.0], "charid": "p1"}},
          "other": {"Type": "MiniGameEntity", "Edit": {"editName": "x"}, "Property": {"position": [5.0, 2.0, 3.0]}}}


class HackTests(unittest.TestCase):
    def begin(self, things):
        real, steps.level = steps.level, lambda name: things if name == SCRIPT else {}
        self.addCleanup(setattr, steps, "level", real)
        self.made, self.over, self.timers, self.cur, self.fields = [], [], [], {}, []
        session = SimpleNamespace(avatar_id=b"me", create_in_space=lambda *args: self.made.append(args) or b"terminal", set_attr=self.set_attr,
                                  enemies=SimpleNamespace(groups=[]))
        quests_ = SimpleNamespace(session=session, made={}, work={}, finish=lambda quest, node: self.over.append(node))
        session.quests = quests_
        session.hacks = lambda: gate.GateSession.hacks(session)
        node = {"Type": "TaskWaitEtsSignal", "Param": {"idx": 22}}
        self.assertIs(steps.work(10168, node), hacking.Hack)
        step = quests_.work[10168] = hacking.Hack(quests_, 10168, "node", node)
        step.later = lambda seconds, what: self.timers.append(what)
        step.begin()
        return session, step

    def set_attr(self, eid, path, value):
        self.assertEqual((eid, path[0]), (b"me", "MiniGame_cur"))
        self.cur[path[1]] = value
        self.fields.append(path[1])

    def shown(self):
        return tuple(self.cur[name] for name in ("type", "step", "subStep", "fromEntityId"))

    def solve(self, session, *part):
        gate.GateSession.cs_MiniGame__CompleteMiniGame(session, b"me", "terminal", *part)

    def test_all_parts(self):
        session, step = self.begin(THINGS)
        kind, props, place = self.made[0]
        self.assertEqual((kind, props["entityKey"], props["charid"], place, list(step.things)), ("MiniGameEntity", "last", "p1", [1.0, 2.0, 3.0], [b"terminal"]))
        step.used(b"terminal")
        self.assertEqual((self.shown(), self.fields[-1]), (("Light", 3, 1, "terminal"), "fromEntityId"))
        for part, then in ((("Light", 3, 1), ("Light", 3, 2, "terminal")), (("Light", 3, 2), ("Light", 4, 1, "terminal")), (("Light", 4, 1), ("", 0, 0, ""))):
            self.assertEqual(self.over, [])
            self.solve(session, *part)
            self.assertEqual(self.shown(), then)
        self.assertEqual(self.over, ["node"])

    def test_only_what_is_open_counts(self):
        session, step = self.begin(THINGS)
        self.solve(session, "Light", 3, 1)  # nothing is open
        step.used(b"terminal")
        self.solve(session, "Light", 4, 1)
        gate.GateSession.cs_MiniGame__CompleteMiniGame(session, b"me", "another", "Light", 3, 1)
        self.assertEqual((step.solved, self.shown()), (0, ("Light", 3, 1, "terminal")))

    def test_he_stops_and_comes_back(self):
        session, step = self.begin(THINGS)
        step.used(b"terminal")
        self.solve(session, "Light", 3, 1)
        gate.GateSession.cs_MiniGame__CancelMiniGame(session, b"me", "terminal", "Light", 3, 2)
        self.assertEqual((self.shown(), self.over), (("", 0, 0, ""), []))
        step.used(b"terminal")
        self.assertEqual(self.shown(), ("Light", 3, 2, "terminal"))

    def test_every_part_only_once(self):
        """The three terminals of 20801 share one puzzle; no part belongs to two terminals."""
        parts = [(kind, puzzle, part) for _, _, puzzles in hacking.HACKS.values() for kind, puzzle, own in puzzles for part in own]
        self.assertEqual(len(parts), len(set(parts)))
        self.assertEqual([hacking.HACKS[20801, idx][2] for idx in (11, 18, 30)], [[("Light", 7, (part,))] for part in (1, 2, 3)])

    def test_without_the_level_script(self):
        self.begin({})
        self.assertEqual((self.made, len(self.timers)), ([], 1))  # it goes on by itself


if __name__ == "__main__":
    unittest.main()
