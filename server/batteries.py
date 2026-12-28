"""Quest steps in which the player carries something to a machine (docs/quests.md): in the camp 630010 a centurion leaves a control core, and with it
the generator of a barrier is shut. He carries it as in a Strike (strikes.arm): another form, with the core in his hands."""
import time

import fights
import missions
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
}


class Carry(steps.Step):
    core, own = None, None  # the core, an entity; the slot of the weapon that he has put away for it

    def begin(self):
        import quests
        script, core, machine, fight = CORES[self.quest, self.param["idx"]]
        found = {fights.name(thing): (key, thing) for key, thing in steps.level(script).items() if fights.name(thing) in (core, machine)}
        if len(found) < 2:  # no level script (runtime/levels)
            return super().begin()
        before = next((node["Param"] for node in quests.script(self.quest)["NodeData"].values() if node["Param"].get("idx") == fight), {})
        spot = steps.spot(before) or missions.place(found[core][1])
        self.script, self.key = script, found[core][0]
        self.core = self.put(*found[core], spot, CORE)
        self.machine = self.put(*found[machine], missions.place(found[machine][1]), MACHINE, Status_state=strikes.READY, Interact_open=1)
        self.things = {self.core: self.key, self.machine: found[machine][0]}
        self.later(LOOK, self.look)

    def put(self, key, thing, spot, choice, **props):
        eid = self.session.create_in_space(thing["Type"], {
            "belongEtsName": self.script, "entityKey": key, "instanceID": key, "createTime": time.time(), "charid": thing["Property"]["charid"],
            "scaleVec3": thing["Property"].get("scaleVec3") or [1.0, 1.0, 1.0], "rotation": thing["Edit"].get("localDirection") or [0.0, 0.0, 0.0],
            **choice, **props}, list(spot))
        self.quests.made.setdefault(self.quest, []).append(eid)
        return eid

    def used(self, eid):
        if eid == self.core and not self.own:
            self.own = strikes.arm(self.session, FORM, eid, {"belongEtsName": self.script, "entityType": "InteractWeaponEntity", "entityKey": self.key})
            if not self.own:  # the table is not there
                return self.done()
            self.session.set_props(eid, {"visible": False})
        elif eid == self.machine and self.own:
            self.empty_hands()
            self.session.set_props(eid, {"Status_state": strikes.DONE, "Interact_open": 0})
            self.done()

    def empty_hands(self):
        if self.own:
            strikes.disarm(self.session, FORM, self.own)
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


steps.OWN.update(dict.fromkeys(CORES, Carry))
