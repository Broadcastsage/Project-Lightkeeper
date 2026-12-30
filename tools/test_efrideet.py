"""Checks server/efrideet.py: the shooting gallery and the fuse box. Offline, with a made-up level script."""
import os
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import gate  # noqa: E402
import efrideet  # noqa: E402
import quests  # noqa: E402
import steps  # noqa: E402

NAMES = ["【0教学】/怪物-教学", "【0教学】/村民-教学", "【1初级挑战】/怪物-dreg-1", "【1初级挑战】/怪物-dreg-2", "【1初级挑战】/村民-1", "【1初级挑战】/怪物-wretch-5",
         "【1初级挑战】/怪物-wretch-6", "【1初级挑战】/村民-3", "【1初级挑战】/怪物-wretch-1", "【1初级挑战】/怪物-wretch-2", "【1初级挑战】/村民-4", "【1初级挑战】/丽塔-4",
         "【4进阶挑战-丽塔4号】/怪物-fallen-1", "【4进阶挑战-丽塔4号】/怪物-fallen-4", "【4进阶挑战-丽塔4号】/怪物-wretch-1", "【4进阶挑战-丽塔4号】/怪物-wretch-3", "/丽塔-4-最终决战"]


def thing(kind, name, parent="", **more):
    return {"Type": kind, "Edit": {"editName": name, "parent": parent}, "Property": {"position": [1.0, 2.0, 3.0], "charid": "s1", **more}}


def gallery():
    script = {folder: thing("EmptyEntity", folder) for folder in {name.split("/")[0] for name in NAMES if name[0] != "/"}}
    return {**script, **{path: thing("TargetDestructiblePad", path.split("/")[1], path.split("/")[0], bornAnim=True) for path in NAMES}}


class EfrideetTests(unittest.TestCase):
    def start(self, quest, idx, level):
        real = steps.level, quests.characters
        steps.level, quests.characters = lambda name: level, dict
        self.addCleanup(lambda: (setattr(steps, "level", real[0]), setattr(quests, "characters", real[1])))
        self.made, self.gone, self.props, self.over, self.timers, self.people = {}, [], {}, [], [], []
        session = SimpleNamespace(create_in_space=self.create, remove_entity=self.gone.append, set_props=lambda eid, props: self.props.__setitem__(eid, props),
                                  create_character=lambda who, quest: self.people.append(who) or b"amy", free=set(), guids={}, position=(0.0, 0.0, 0.0))
        node = {"Type": "TaskWaitEtsSignal", "Param": {"idx": idx}}
        quests_ = SimpleNamespace(session=session, made={}, work={}, people={}, standing={}, finish=lambda quest, node: self.over.append(node), character=lambda name: None)
        step = steps.work(quest, node)(quests_, quest, "node", node)
        step.later = lambda seconds, what: self.timers.append(what)
        step.begin()
        return step

    def create(self, kind, props, place):
        eid = b"%d" % len(self.made)
        self.made[eid] = kind, props, place
        return eid

    def wait(self):
        timers, self.timers = self.timers, []
        for what in timers:
            what()

    def test_all_rounds(self):
        step, rounds = self.start(20826, 63, gallery()), []
        while not self.over:
            rounds.append((sorted(step.targets.values()), sorted(step.wrong.values())))
            for eid in list(step.targets):
                self.assertTrue(step.hit(eid))
                self.assertEqual(self.props[eid], {"Status_state": steps.BROKEN})
            self.wait()
        self.assertEqual(len(rounds), len(efrideet.ROUNDS))
        self.assertEqual(rounds[0], (["【0教学】/怪物-教学"], ["【0教学】/村民-教学"]))
        self.assertEqual(rounds[3], (["【1初级挑战】/怪物-wretch-1"], ["【1初级挑战】/村民-4"]))
        self.assertEqual(rounds[-1], (["/丽塔-4-最终决战"], []))
        kind, props, place = self.made[b"0"]
        self.assertEqual((kind, props["charid"], props["bornAnim"], props["Status_state"], place), ("TargetDestructiblePad", "s1", True, steps.WHOLE, [1.0, 2.0, 3.0]))

    def test_a_villager(self):
        step = self.start(20826, 63, gallery())
        wrong, right = next(iter(step.wrong)), next(iter(step.targets))
        self.assertTrue(step.hit(wrong))
        self.assertFalse(step.hit(right))  # too late, the round begins again
        self.wait()
        self.assertEqual((step.round, len(step.targets), len(step.wrong), set(self.gone)), (0, 1, 1, {wrong, right}))
        self.assertFalse(step.hit(b"somebody else"))

    def test_the_paint(self):
        armed, disarmed = [], []
        real = efrideet.strikes.arm, efrideet.strikes.disarm
        efrideet.strikes.arm, efrideet.strikes.disarm = lambda session, form, *rest: armed.append(form) or 1, lambda session, form, own: disarmed.append(form)
        self.addCleanup(lambda: (setattr(efrideet.strikes, "arm", real[0]), setattr(efrideet.strikes, "disarm", real[1])))
        step = self.start(20826, 10, {"ball": thing("StickerInteractMissileEntity", efrideet.Paint.NAME)})
        session = step.session
        session.combat, session.quests = SimpleNamespace(dead=False), step.quests
        session.leviathan, session.acts, step.quests.work[20826] = SimpleNamespace(orb=None), SimpleNamespace(slag=[]), step
        session.crew = SimpleNamespace(lead=session)
        session.thrown = lambda eid: gate.GateSession.thrown(session, eid)
        self.assertEqual((self.made[step.ball.eid][0], self.made[step.ball.eid][2]), ("StickerInteractMissileEntity", (1.0, 2.0, 3.0)))
        for number in range(1, efrideet.Paint.THROWS + 1):
            eid = step.ball.eid
            self.assertEqual((list(step.things), self.over), ([eid], []))
            step.used(eid)
            gate.GateSession.cs_MissileEntity__CalibrationEntityPosition(session, eid, (1.0, 3.0, 5.0))
            gate.GateSession.cs_MissileEntity__OnHitScene(session, eid, (1.0, 3.0, 9.0))
            self.assertEqual((step.thrown, len(armed), len(disarmed)), (number, number, number))
            self.assertIn(eid, self.gone)
        self.assertEqual(self.over, ["node"])
        step.leave()
        self.assertEqual(step.ball.eid, None)

    def test_his_hands_are_empty_again_in_haven(self):
        """There he has no weapon that he could take back: that is a slot of its own."""
        strikes, real = efrideet.strikes, (efrideet.strikes.combat.table, efrideet.strikes.skills)
        self.addCleanup(lambda: (setattr(strikes.combat, "table", real[0]), setattr(strikes, "skills", real[1])))
        strikes.combat.table = lambda name: {"Data": {"10044": {"tmpUseWeapon": 5, "TransformID": 6}}}
        strikes.skills = lambda *args: None
        nothing = lambda *args, **more: None  # noqa: E731
        session = SimpleNamespace(avatar_id=b"me", slot="", ammo={}, combat=SimpleNamespace(numbers=iter([1, 2])), set_props=nothing, set_attr=nothing, entity_call=nothing)
        self.assertEqual(strikes.arm(session, "10044", b"ball", {}), gate.NO_WEAPON)
        session.slot, session.ammo = "kinetic", {"kinetic": []}
        self.assertEqual(strikes.arm(session, "10044", b"ball", {}), "kinetic")

    def test_a_ball_in_the_hand_and_a_fall(self):
        real = efrideet.strikes.arm, efrideet.strikes.disarm
        efrideet.strikes.arm = efrideet.strikes.disarm = lambda *args: 1
        self.addCleanup(lambda: (setattr(efrideet.strikes, "arm", real[0]), setattr(efrideet.strikes, "disarm", real[1])))
        step = self.start(20826, 10, {"ball": thing("StickerInteractMissileEntity", efrideet.Paint.NAME)})
        step.session.combat = SimpleNamespace(dead=True)
        step.used(step.ball.eid)
        step.tick((0.0, 0.0, 0.0), 0.1)  # he dies with it
        self.assertEqual((step.ball.own, list(step.things)), (None, [step.ball.eid]))
        step.ball.land()  # it falls out of the place: that is no throw at a wall
        self.assertEqual((step.thrown, self.over), (0, []))

    def test_the_arcade(self):
        machines = [b"machine"]
        real = efrideet.Arcade.__init__
        efrideet.Arcade.__init__ = lambda work, quests_, *rest: (setattr(quests_.session, "haven", SimpleNamespace(machines=lambda: machines, free=lambda eid: None)), real(work, quests_, *rest))[1]
        self.addCleanup(setattr, efrideet.Arcade, "__init__", real)
        step = self.start(20826, 22, {})
        self.assertEqual((self.over, self.timers), ([], []))
        step.quests.work[20826], step.session.quests = step, step.quests
        gate.GateSession.cs_LeaveGameArcade(step.session, b"machine")
        self.assertEqual(self.over, ["node"])
        machines.clear()
        self.start(20826, 22, {})
        self.assertEqual(len(self.timers), 1)  # no machine: it goes on by itself

    def test_the_light(self):
        points = [{"Property": {"node": [float(x), 0.0, 0.0]}} for x in (0, 9)]
        amy = {**thing("Npc", "艾米-酒馆引路"), "PrefabID": "NPC_X"}
        step = self.start(20824, 35, {"box": thing("InteractEntity", efrideet.Light.BOX), "amy": amy, "way": thing("MonsterAIPath", "AI路径", nodeList=points)})
        self.assertEqual((len(self.people), self.over), (1, []))
        step.used(next(iter(step.things)))
        self.assertEqual(self.over, ["node"])

    def test_without_the_level_script(self):
        for quest, idx in ((20826, 63), (20826, 10), (20824, 35)):
            self.start(quest, idx, {})
            self.assertEqual((self.made, len(self.timers)), ({}, 1))  # it goes on by itself


if __name__ == "__main__":
    unittest.main()
