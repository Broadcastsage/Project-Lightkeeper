"""Checks server/wounded.py: the wounded of a quest that the player heals with an ability. Offline, with a made-up level script."""
import os
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import gate  # noqa: E402,F401
import quests  # noqa: E402
import steps  # noqa: E402
import wounded  # noqa: E402

SCRIPT, NAMES = wounded.WOUNDED[20412, 205]
PLACES = [[0.0, 0.0, 0.0], [14.0, 0.0, 0.0], [14.0, 0.0, 8.0]]


class WoundedTests(unittest.TestCase):
    def begin(self, there=()):
        real = steps.level, quests.characters
        self.addCleanup(lambda: (setattr(steps, "level", real[0]), setattr(quests, "characters", real[1])))
        people = {f"{SCRIPT}_{n}": {"position": place} for n, place in enumerate(PLACES)}
        steps.level = lambda name: {str(n): {"Edit": {"editName": name}} for n, name in enumerate(NAMES)} if self.known else {}
        quests.characters = lambda: people
        self.over, self.timers, self.gone = [], [], []
        session = SimpleNamespace(position=(0.0, 0.0, 0.0), free=set(), log=lambda *args: None, remove_entity=self.gone.append, enemies=SimpleNamespace(groups=[]),
                                  create_character=lambda who, quest: b"%d" % PLACES.index(who["position"]))
        quests_ = SimpleNamespace(session=session, work={}, people={}, character=lambda name: name in there, finish=lambda quest, node: self.over.append(node))
        node = {"Type": "TaskWaitEtsSignal", "Param": {"idx": 205}}
        step = quests_.work[20412] = steps.work(20412, node)(quests_, 20412, "node", node)
        step.later = lambda seconds, what: self.timers.append(what)
        step.begin()
        return session, quests_, step

    known = True

    def test_all_three(self):
        session, quests_, step = self.begin()
        self.assertEqual((len(quests_.people), session.free), (3, {b"0", b"1", b"2"}))
        quests.Quests.helped(quests_)
        self.assertEqual((len(step.left), self.timers), (2, []))
        quests.Quests.helped(quests_)  # nobody else is near
        self.assertEqual(len(step.left), 2)
        session.position = 12.0, 0.0, 4.0
        quests.Quests.helped(quests_)
        self.timers.pop()()
        self.assertEqual(self.over, ["node"])
        step.leave()
        self.assertEqual((quests_.people, len(self.gone)), ({}, 3))

    def test_somebody_who_is_there_anyway_stays(self):
        _, quests_, step = self.begin([f"{SCRIPT}_0"])
        self.assertEqual((sorted(quests_.people), len(step.left)), ([b"1", b"2"], 3))
        step.leave()
        self.assertEqual(sorted(self.gone), [b"1", b"2"])

    def test_he_follows_another_quest(self):
        """The step is known then, but has not begun."""
        node = {"Type": "TaskWaitEtsSignal", "Param": {"idx": 205}}
        step = wounded.Heal(SimpleNamespace(session=SimpleNamespace(position=(0.0, 0.0, 0.0))), 20412, "node", node)
        step.helped()
        step.leave()

    def test_without_the_level_script(self):
        self.known = False
        self.begin()
        self.assertEqual(len(self.timers), 1)  # it goes on by itself


if __name__ == "__main__":
    unittest.main()
