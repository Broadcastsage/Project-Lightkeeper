"""Quest steps in which something is carried to a machine (server/batteries.py): made-up places, no game and no level scripts needed.

python -I tools/test_batteries.py"""
import os
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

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

    def test_another_form(self):
        """The battery of 10232 is carried as something else than a control core, and its machine has no model but a prefab."""
        battery, machine = thing("InteractWeaponEntity", "卡巴尔便携电池（pq8）", 1.0), thing("InteractSubmitorEntity", "组件-电池提交", 30.0)
        del machine["Property"]["charid"]
        machine["PrefabID"] = "Strike2Transmission"
        steps.level = lambda script: {"battery": battery, "machine": machine}
        made = []
        self.session.create_in_space = lambda kind, props, place: made.append(props) or props["entityKey"].encode()
        self.step.quest, self.step.param = 10232, {"idx": 19}
        self.step.begin()
        results = [one["Interact_cfgs"][0]["interactResult"] for one in made]
        self.assertEqual((results[0]["pickUpLiteTransformID"], results[1]["transformsLiteExit"]), (10046, [10046]))
        self.assertEqual((made[1]["sunshinePrefabID"], "charid" in made[1]), ("Strike2Transmission", False))
        self.step.used(b"battery")
        self.step.used(b"machine")
        self.assertEqual((self.hands, self.over), (["10046", "kinetic"], ["step"]))
        self.assertEqual(batteries.CORE["Interact_cfgs"][0]["interactResult"]["pickUpLiteTransformID"], 10024)  # that one stays as it is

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


class KeysTests(CarryTests):  # with the same made-up session
    """Two cores for one machine."""
    def keys(self, idx, monsters=()):
        script, cores, machine = batteries.KEYS[201003, idx]
        named = [*((name, "InteractWeaponEntity") for name in cores), *((name, "BatchSpawn") for name in cores.values()), (machine, "InteractSubmitorEntity")]
        steps.level = lambda name: {who: thing(kind, who, float(number)) for number, (who, kind) in enumerate(named)} if name == script else {}
        node = {"Type": "TaskEtsVarCheck", "Param": {"idx": idx}}
        self.assertIs(steps.work(201003, node), batteries.Keys)
        step = batteries.Keys(self.step.quests, 201003, "step", node)
        step.later = lambda seconds, what: self.timers.append(what)
        return step, [name.encode() for name in cores], machine.encode()

    def test_two_keys(self):
        step, (one, two), machine = self.keys(5)
        step.begin()
        self.assertEqual([place for _, _, place in self.made], [[4.0, 0.0, 0.0], [2.0, 0.0, 0.0], [3.0, 0.0, 0.0]])  # the cores: where the groups are
        for core in (one, two):
            self.timers.pop()()
            self.assertEqual(self.over, [])
            step.used(machine)  # with empty hands
            step.used(core)
            step.used(two)  # one at a time
            self.session.combat.dead = core is one  # he dies with the first one, and takes it again
            step.look()
            self.session.combat.dead = False
            step.used(core)
            step.used(machine)
        self.assertEqual((step.placed, step.own), (2, None))
        self.assertIn((machine, {"Status_state": strikes.DONE, "Interact_open": 0}), self.told)
        while self.timers and not self.over:
            self.timers.pop()()
        self.assertEqual(self.over, ["step"])

    def test_after_the_fight(self):
        step, cores, machine = self.keys(16)
        self.assertTrue(steps.fights.of(201003, {"Param": {"idx": 16}}))
        real, steps.Waves.begin = steps.Waves.begin, lambda work: setattr(work, "total", 1) or work.look()
        self.addCleanup(setattr, steps.Waves, "begin", real)
        step.begin()
        self.assertEqual(len(self.made), 1)  # only the machine
        step.killed = 1
        step.look()
        self.assertEqual((len(self.made), self.over), (3, []))

    def test_keys_without_the_level_script(self):
        step, _, _ = self.keys(5)
        steps.level = lambda name: {}
        self.timers.clear()
        self.session.log = lambda text: None
        self.session.spaceno = 0
        step.begin()
        self.assertEqual((self.made, len(self.timers)), ([], 1))  # it goes on by itself


class GeneratorTests(unittest.TestCase):
    def setUp(self):
        self.script = {"core": thing("CombatDestructible", "战斗可破坏物", 15),
                       "guard": thing("Monster", "辅助士兵1", 1),
                       "slag": dict(thing("InteractMissileEntity", "格纳库熔渣1", 2), MissileEntity={"trueBulletID": 581})}
        self.enterContext(patch.object(steps, "level", return_value=self.script))
        self.enterContext(patch.object(strikes, "arm", return_value="kinetic"))
        self.disarm = self.enterContext(patch.object(strikes, "disarm"))
        self.s = s = Mock()
        s.combat.dead = False
        s.create_in_space.side_effect = [b"target", b"slag", b"second", b"third"]
        node = {"Type": "TaskEtsVarCheck", "Param": {"idx": 6}}
        self.work = work = steps.work(630012, node)(SimpleNamespace(session=s, made={}), 630012, "step", node)
        work.later = Mock()

    def test_throw(self):
        w = self.work
        w.begin()
        self.assertEqual(w.ball.home, (1, 0, 0))
        w.used(b"slag")
        w.ball.fly([4, 1, 0])
        self.disarm.assert_called_once_with(self.s, "10012", "kinetic")
        w.ball.land([7, 1, 0])
        w.tick(None, 0.1)
        self.assertFalse(w.enough())
        self.assertIn(b"second", w.things)
        w.used(b"second")
        w.ball.fly([15, 1, 0])
        self.assertTrue(w.enough())
        self.assertIsNone(w.ball.eid)

    def test_death_and_leave(self):
        w = self.work
        w.begin()
        w.used(b"slag")
        self.s.combat.dead = True
        w.tick(None, 0.1)
        self.assertIn(b"second", w.things)
        self.assertIsNone(w.ball.own)
        w.leave()
        self.s.remove_entity.assert_called_with(b"second")

    def test_missing_slag(self):
        del self.script["slag"]
        self.work.begin()
        self.assertIsNone(self.work.ball)
        self.assertTrue(self.work.hit(b"target"))


if __name__ == "__main__":
    unittest.main()
