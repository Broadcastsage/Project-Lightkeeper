"""Steps of Efrideet's quests that are neither a fight nor a talk (docs/quests.md): the light in the bar (20824), the paint on the wall,
the game in the bar and the shooting gallery of the Nine (20826)."""
import re
import time

import fights
import missions
import orbs
import steps
import strikes
import walkers

INTERACT = 99  # InteractData: "Interact"
PAUSE = 1.5  # seconds between two rounds; ours
SCRIPT = "Efrideet_Quest03_Nine"
# What the client wants to know about a target
SHOWS = ("charid", "scaleVec3", "shapeArgs", "shapeOffset", "shapeType", "bornAnim", "destroyAnim", "brokenScale", "brokenUsePhysic", "configureRBData",
         "destroyWhenBroken", "selfAdsorbedLevel", "ignoredByMonster")
# (what he has to shoot, what not) for each round: "folder/name" in the level script, by the folders and so that no two are in one spot; ours
ROUNDS = [
    ("^【0教学】/怪物", "^【0教学】/村民"),
    ("^【1初级挑战】/怪物-dreg", "^【1初级挑战】/村民-1$"),
    ("^【1初级挑战】/怪物-wretch-[56]$", "^【1初级挑战】/村民-3$"),
    ("^【1初级挑战】/怪物-wretch-1$", "^【1初级挑战】/村民-4$"),
    ("^【1初级挑战】/丽塔-4$", None),
    ("^【4进阶挑战-丽塔4号】/怪物-fallen-[123]$", None),
    ("^【4进阶挑战-丽塔4号】/怪物-(fallen-[45]|wretch-[12])$", None),
    ("^【4进阶挑战-丽塔4号】/怪物-wretch-[34]$", None),
    ("/丽塔-4-最终决战$", None),
]


class Gallery(steps.Step):
    """Cardboard monsters to shoot, and villagers to spare. Whoever hits a villager has to do the round again; ours."""
    round, waits = 0, False

    def __init__(self, *args):
        super().__init__(*args)
        self.targets, self.wrong, self.laid = {}, {}, []  # what he has to shoot, and what not: entity id -> its key; all of the round

    def begin(self):
        self.lay()
        if not self.targets:  # no level script (runtime/levels)
            super().begin()

    def lay(self):
        self.clear()
        self.waits, script = False, steps.level(SCRIPT)
        for key, thing in script.items():
            if thing["Type"] == "TargetDestructiblePad":
                path = f"{fights.name(script.get(thing['Edit'].get('parent'), {}))}/{fights.name(thing)}"
                for pattern, them in zip(ROUNDS[self.round], (self.targets, self.wrong)):
                    if pattern and re.search(pattern, path):
                        them[self.put(key, thing)] = key

    def put(self, key, thing):
        inside = thing["Property"]
        eid = self.session.create_in_space(thing["Type"], {
            "belongEtsName": SCRIPT, "entityKey": key, "instanceID": key, "rotation": thing["Edit"].get("localDirection") or [0.0, 0.0, 0.0],
            **{name: inside[name] for name in SHOWS if inside.get(name) not in (None, "")}, "Status_state": steps.WHOLE}, missions.place(thing))
        self.quests.made.setdefault(self.quest, []).append(eid)
        self.laid.append(eid)
        return eid

    def clear(self):
        for eid in self.laid:
            self.session.remove_entity(eid)
            self.quests.made[self.quest].remove(eid)
        self.targets, self.wrong, self.laid = {}, {}, []

    def hit(self, eid):
        them = self.wrong if eid in self.wrong else self.targets
        if eid not in them or self.waits:
            return False
        del them[eid]
        self.session.set_props(eid, {"Status_state": steps.BROKEN})
        if them is self.wrong:
            self.waits = True
        elif not self.targets:
            self.waits = True
            self.round += 1
        if self.waits:
            self.later(PAUSE, self.lay if self.round < len(ROUNDS) else self.done)
        return True


class Light(walkers.Guide):
    """The Ghost Amy shows the way to the fuse box of the bar. Without light nobody plays cards."""
    BOX = "[I]和电源前的艾米对话"

    def begin(self):
        script = walkers.GUIDES[self.quest, self.param["idx"]][0]
        key, box = next(((key, thing) for key, thing in steps.level(script).items() if fights.name(thing) == self.BOX), (None, None))
        if not box:  # no level script (runtime/levels)
            return steps.Step.begin(self)
        super().begin()
        eid = self.session.create_in_space(box["Type"], {
            "belongEtsName": script, "entityKey": key, "instanceID": key, "charid": box["Property"]["charid"], "createTime": time.time(),
            **strikes.usable(INTERACT, 0, None)}, missions.place(box))
        self.quests.made.setdefault(self.quest, []).append(eid)
        self.things = {eid: key}

    def used(self, eid):
        self.done()


class Ball(orbs.Orb):
    """A paint ball. The client makes the spot where it hits."""
    form, kind = "10044", "StickerInteractMissileEntity"

    def props(self, away):
        return {"charid": "s5311", "MissileEntity_trueBulletID": 593, "MissileEntity_lockAndHit": True, "MissileEntity_filterEntityTypeList": [],
                "GuideUI_visible": 1, **strikes.usable(10007, 0, None, pickUpLiteTransformID=int(self.form))}

    def land(self, spot=None, enemy=None):
        """There is always one at the bucket."""
        self.lie(self.home)
        if spot:
            self.hit(spot)


class Paint(steps.Step):
    """He throws paint at a wall; any wall will do."""
    NAME, THROWS = "贴花投掷物", 3  # how often: ours
    ball, thrown = None, 0

    def begin(self):
        thing = next((thing for thing in steps.level("Efrideet_Quest03_HAV").values() if fights.name(thing) == self.NAME), None)
        if not thing:  # no level script (runtime/levels)
            return super().begin()
        x, y, z = missions.place(thing)
        self.ball = Ball(self.session, 0, (x, y - orbs.HIGHER, z), self.painted)
        self.things = {self.ball.eid: self.NAME}

    def used(self, eid):
        self.ball.take()

    def painted(self, spot):
        self.thrown += 1
        self.things = {self.ball.eid: self.NAME}
        if self.thrown >= self.THROWS:
            self.done()

    def tick(self, player, step):
        if self.ball:
            if self.ball.own and self.session.combat.dead:
                self.ball.lie(self.ball.home)
            self.ball.tick(time.monotonic())
            self.things = {self.ball.eid: self.NAME}
        return []

    def leave(self):
        if self.ball:
            self.ball.remove()
        super().leave()


class Arcade(steps.Step):
    """He plays at one of the machines in the bar (haven.py): once is enough, however it ends; ours."""
    def begin(self):
        if not self.session.haven.machines():  # no level script (runtime/levels)
            super().begin()

    def played(self):
        self.done()


walkers.GUIDES[20824, 35] = ("Efrideet_Quest02_HAV", "艾米-酒馆引路", ["AI路径"])
steps.OWN.update({(20824, 35): Light, (20826, 10): Paint, (20826, 22): Arcade, (20826, 63): Gallery})
