"""Quest steps in which the player carries something to a machine (docs/quests.md): in the camp 630010 a centurion leaves a control core, and with it
the generator of a barrier is shut. He carries it as in a Strike (strikes.arm): another form, with the core in his hands."""
import time

import fights
import missions
import orbs
import steps
import strikes

LOOK = 0.5  # seconds
FORM = "10024"  # SkillLiteTransformData: "Cabal control core"; its weapon o3951 is the model of the core in the level script
CORE = strikes.usable(84, 200045, (8, "104006"), pickUpLiteTransformID=int(FORM))
MACHINE = strikes.usable(67, 200047, (4, ""), transformsLiteExit=[int(FORM)])
# (quest, idx of the step) -> (level script, the core, the machine, the step with the fight before, whose enemy leaves the core)
CORES = {
    (630010, 1): ("Camp_StrangeLair_Common", "控制核心1", "塞球点", 9),
    (630010, 16): ("Camp_StrangeLair_Common", "控制核心2", "塞球点1", 13),
    (10232, 19): ("PQ_C8-2", "卡巴尔便携电池（pq8）", "组件-电池提交", 13),  # a battery of the Cabal
}
FORMS = {(10232, 19): "10046"}  # what he carries it as, if it is no control core; its weapon o3971 is the battery

# The keys of two warheads: the same cores, two for each. (level script, {core: the group of the centurion who has it}, the machine)
KEYS = {
    (201003, 5): ("Quest1", {"球1": "A20 机制1E军团3N", "球2": "A21 机制1E辅助2N"}, "05 塞球点A"),
    (201003, 16): ("Quest1", {"球3": "B20 军团3N 机制1E", "球4": "B21 军团3N 机制1E"}, "05 塞球点B"),
}


def usable(choice, form):
    """CORE or MACHINE for another form."""
    result = choice["Interact_cfgs"][0]["interactResult"]
    new = {"pickUpLiteTransformID": int(form)} if result["pickUpLiteTransformID"] else {"transformsLiteExit": [int(form)]}
    return {**choice, "Interact_cfgs": [{**choice["Interact_cfgs"][0], "interactResult": {**result, **new}}]}


class Carry(steps.Step):
    form = FORM
    core, own = None, None  # the core, an entity; the slot of the weapon that he has put away for it

    def begin(self):
        import quests
        script, core, machine, fight = CORES[self.quest, self.param["idx"]]
        found = {fights.name(thing): (key, thing) for key, thing in steps.level(script).items() if fights.name(thing) in (core, machine)}
        if len(found) < 2:  # no level script (runtime/levels)
            return super().begin()
        before = next((node["Param"] for node in quests.script(self.quest)["NodeData"].values() if node["Param"].get("idx") == fight), {})
        spot = steps.spot(before) or missions.place(found[core][1])
        self.script, self.key, self.form = script, found[core][0], FORMS.get((self.quest, self.param["idx"]), FORM)
        self.core = self.put(*found[core], spot, usable(CORE, self.form))
        self.machine = self.put(*found[machine], missions.place(found[machine][1]), usable(MACHINE, self.form), Status_state=strikes.READY, Interact_open=1)
        self.things = {self.core: self.key, self.machine: found[machine][0]}
        self.later(LOOK, self.look)

    def put(self, key, thing, spot, choice, **props):
        eid = self.session.create_in_space(thing["Type"], {
            "belongEtsName": self.script, "entityKey": key, "instanceID": key, "createTime": time.time(),
            **({"charid": thing["Property"]["charid"]} if thing["Property"].get("charid") else {"sunshinePrefabID": thing["PrefabID"]}),
            "scaleVec3": thing["Property"].get("scaleVec3") or [1.0, 1.0, 1.0], "rotation": thing["Edit"].get("localDirection") or [0.0, 0.0, 0.0],
            **choice, **props}, list(spot))
        self.quests.made.setdefault(self.quest, []).append(eid)
        return eid

    def used(self, eid):
        if eid == self.core and not self.own:
            self.own = strikes.arm(self.session, self.form, eid, {"belongEtsName": self.script, "entityType": "InteractWeaponEntity", "entityKey": self.key})
            if not self.own:  # the table is not there
                return self.done()
            self.session.set_props(eid, {"visible": False})
        elif eid == self.machine and self.own:
            self.empty_hands()
            self.session.set_props(eid, {"Status_state": strikes.DONE, "Interact_open": 0})
            self.done()

    def empty_hands(self):
        if self.own:
            strikes.disarm(self.session, self.form, self.own)
            self.own = None

    def look(self):
        """If he dies, the core lies at its place again."""
        if self.own and self.session.combat.dead:
            self.empty_hands()
            self.session.set_props(self.core, {"visible": True, "Interact_carryOwnerID": ""})
        self.later(LOOK, self.look)

    def leave(self):
        self.empty_hands()
        super().leave()


class Keys(Carry, steps.Waves):
    """Several cores, one after the other. If there is a fight in this step, they are there when it is won."""
    def __init__(self, *args):
        super().__init__(*args)
        self.cores, self.placed, self.laid_out = {}, 0, False  # core, an entity -> its key

    def begin(self):
        self.script, cores, machine = KEYS[self.quest, self.param["idx"]]
        self.found = {fights.name(thing): (key, thing) for key, thing in steps.level(self.script).items()}
        if not all(name in self.found for name in (*cores, *cores.values(), machine)):  # no level script (runtime/levels)
            return steps.Waves.begin(self)
        key, thing = self.found[machine]
        self.machine = self.put(key, thing, missions.place(thing), MACHINE, Status_state=strikes.READY, Interact_open=1)
        self.things = {self.machine: key}
        steps.Waves.begin(self) if fights.of(self.quest, {"Param": self.param}) else self.look()

    def enough(self):
        cores = KEYS[self.quest, self.param["idx"]][1]
        if self.machine and not self.laid_out:
            self.laid_out = True
            for name, group in cores.items():
                key, thing = self.found[name]
                self.cores[self.put(key, thing, fights.place(self.found[group][1]), CORE)] = key
            self.things.update(self.cores)
        return not self.machine or self.placed >= len(cores)

    machine = None

    def look(self):
        if self.own and self.session.combat.dead:
            self.empty_hands()
            self.session.set_props(self.core, {"visible": True, "Interact_carryOwnerID": ""})
        steps.Waves.look(self)

    def used(self, eid):
        if eid in self.cores and not self.own:
            self.core, self.key = eid, self.cores[eid]
            self.own = strikes.arm(self.session, FORM, eid, {"belongEtsName": self.script, "entityType": "InteractWeaponEntity", "entityKey": self.key})
            if not self.own:  # the table is not there
                self.placed = len(self.cores)
            self.session.set_props(eid, {"visible": False})
        elif eid == self.machine and self.own:
            self.empty_hands()
            self.placed += 1
            del self.cores[self.core], self.things[self.core]  # it stays out of sight
            if self.enough():
                self.session.set_props(eid, {"Status_state": strikes.DONE, "Interact_open": 0})


class Generator(steps.Waves):
    """The three shield generators in camp 630012. The nearby support soldier leaves slag."""
    ball = None

    def begin(self):
        super().begin()
        if len(self.targets) != 1:
            return
        script = steps.level("Camp_CabalM10_Common")
        number = {6: 1, 11: 2, 13: 3}[self.param["idx"]]
        source = next((v for v in script.values() if fights.name(v) == f"辅助士兵{number}"), None)
        if not source or not any(v["Type"] == "InteractMissileEntity" and fights.name(v) == f"格纳库熔渣{number}"
                                 and v.get("MissileEntity", {}).get("trueBulletID") == 581 for v in script.values()):
            return
        self.ball = orbs.Slag(self.session, 0, tuple(fights.place(source)), self.hit)
        self.ball.spots = {eid: fights.place(script[key]) for eid, key in self.targets.items()}
        self.things = {self.ball.eid: "slag"}

    def used(self, eid):
        if self.ball and self.targets and self.ball.eid == eid:
            self.ball.take()

    def tick(self, player, step):
        if self.ball and self.ball.eid and self.targets:
            if self.ball.own and self.session.combat.dead:
                self.ball.lie(self.ball.home)
            self.ball.tick(time.monotonic())
            self.things = {self.ball.eid: "slag"}
        return []

    def leave(self):
        if self.ball:
            self.ball.remove()
        super().leave()


steps.OWN.update({**dict.fromkeys(CORES, Carry), **dict.fromkeys(KEYS, Keys),
                  **dict.fromkeys(((630012, 6), (630012, 11), (630012, 13)), Generator)})
