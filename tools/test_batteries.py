"""Quest steps in which something is carried to a machine (server/batteries.py): made-up places, no game and no level scripts needed.

python -I tools/test_batteries.py"""
import os
import sys
from types import SimpleNamespace
import unittest

sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "server"))
import gate  # noqa: E402, F401
import quests  # noqa: E402
import batteries  # noqa: E402
import steps  # noqa: E402
import strikes  # noqa: E402


def thing(kind, name, x):
    return {"Type": kind, "script": "S", "Edit": {"editName": name}, "Property": {"position": [x, 0.0, 0.0], "charid": name}}


THINGS = {"core": thing("InteractWeaponEntity", "控制核心1", 1.0), "machine": thing("InteractSubmitorEntity", "塞球点", 30.0)}
FIGHT = {"Type": "TaskKillMonster", "Param": {"idx": 9, "position": [10.0, 0.0, 5.0]}}
STEP = {"Type": "TaskEtsVarCheck", "Param": {"idx": 1}}


class CarryTests(unittest.TestCase):
    def setUp(self):
        self.real = steps.level, quests.script, strikes.arm, strikes.disarm
        steps.level = lambda script: THINGS
        quests.script = lambda quest: {"NodeData": {"fight": FIGHT, "step": STEP}}
        strikes.arm = lambda session, form, eid, data: self.hands.append(form) or "kinetic"
        strikes.disarm = lambda session, form, own: self.hands.append(own)
        self.hands, self.made, self.told, self.over, self.timers = [], [], [], [], []
        self.session = SimpleNamespace(combat=SimpleNamespace(dead=False), create_in_space=self.create,
                                       set_props=lambda eid, props: self.told.append((eid, props)))
        self.assertIs(steps.work(630010, STEP), batteries.Carry)
        self.step = batteries.Carry(SimpleNamespace(session=self.session, made={}, work={}, finish=lambda quest, node: self.over.append(node)),
                                    630010, "step", STEP)
        self.step.later = lambda seconds, what: self.timers.append(what)

    def tearDown(self):
        steps.level, quests.script, strikes.arm, strikes.disarm = self.real

    def create(self, kind, props, place):
        self.made.append((kind, props["entityKey"], place))
        return props["entityKey"].encode()

    def test_carried(self):
        self.step.begin()
        self.assertEqual(self.made, [("InteractWeaponEntity", "core", [10.0, 0.0, 5.0]), ("InteractSubmitorEntity", "machine", [30.0, 0.0, 0.0])])
        self.step.used(b"machine")  # with empty hands
        self.assertEqual((self.hands, self.over), ([], []))
        self.step.used(b"core")
        self.step.used(b"core")
        self.assertEqual((self.hands, self.told), ([batteries.FORM], [(b"core", {"visible": False})]))
        self.step.used(b"machine")
        self.assertEqual((self.hands, self.over), ([batteries.FORM, "kinetic"], ["step"]))
        self.step.leave()
        self.assertEqual(len(self.hands), 2)  # only once

    def test_he_dies(self):
        self.step.begin()
        self.step.used(b"core")
        self.session.combat.dead = True
        self.timers.pop()()
        self.assertEqual((self.hands[-1], self.told[-1]), ("kinetic", (b"core", {"visible": True, "Interact_carryOwnerID": ""})))
        self.session.combat.dead = False
        self.step.used(b"core")
        self.step.used(b"machine")
        self.assertEqual(self.over, ["step"])

    def test_he_follows_another_quest(self):
        self.step.begin()
        self.step.used(b"core")
        self.step.leave()
        self.assertEqual(self.hands, [batteries.FORM, "kinetic"])

    def test_without_level_script(self):
        steps.level = lambda script: {}
        self.step.begin()
        self.assertEqual((self.made, len(self.timers)), ([], 1))  # as before: it goes on by itself


if __name__ == "__main__":
    unittest.main()
