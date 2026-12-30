"""The Gate of Thirst (quest 10211, docs/quests.md): the player lights its two braziers with a shot each, and the gate dissolves.

The things and their effects are in the level script: the braziers, their flames, those along the way there, the gate, and its end. When which of
them shows is ours. In the live game only some abilities could light them (effectSkillList); here every hit does."""
import time

import fights
import missions
import steps

SCRIPT, STEP = "PQ-D9-01-bb3", (10211, 203)
BRAZIER, FLAME, ALONG = "破坏物_火炬", "火炬{}火焰", "沿途火焰"
GATE, FADES = "2-2_渴欲之门大门", "2-2_渴欲之门大门消散"
DISSOLVES = 4.0  # seconds until the step is over; ours
SHOWS = ("charid", "sceneEffectIDStr", "effectScale", "effectPosition", "effectRotation", "effectLevel", "scaleVec3", "playSpeed", "time", "isDoor",
         "shapeLayer", "disappearRBRatio", "playAfterReconnect")


class Braziers(steps.Waves):
    def begin(self):
        self.gate, self.open = self.show(GATE), False
        super().begin()

    def show(self, name, stays=False):
        """One of the effects of the level script, until the end of the step or until the player leaves the place."""
        things = {key: {**thing, "script": SCRIPT} for key, thing in steps.level(SCRIPT).items()}
        key = next((key for key, thing in things.items() if thing["Type"] == "SceneModelEffect" and fights.name(thing) == name), None)
        if not key:
            return None
        own = things[key]["Property"]
        eid = self.session.create_in_space("SceneModelEffect", {
            **missions.ids(things, key), **{each: own[each] for each in SHOWS if each in own}, "createTime": time.time()}, missions.place(things[key]))
        if not stays:
            self.quests.made.setdefault(self.quest, []).append(eid)
        return eid

    def hit(self, eid):
        name = fights.name(steps.level(SCRIPT).get(self.targets.get(eid), {}))
        if not super().hit(eid):
            return False
        self.show(FLAME.format(name.removeprefix(BRAZIER)), True)
        if not self.targets:
            for number in range(1, 5):
                self.show(f"{ALONG}{number}", True)
            if self.gate:
                self.session.remove_entity(self.gate)
            self.show(FADES)
            self.later(DISSOLVES, self.opened)
        return True

    def opened(self):
        self.open = True

    def enough(self):
        return super().enough() and self.open


class Portal(steps.Step):
    """The portal after the braziers, before the quest changes to a mission."""
    def begin(self):
        target = self.param.get("guideTargetEntity")
        for key, thing in steps.things(target).items():
            if thing["entityType"] == "InteractEntity":
                eid = self.quests.make(self.quest, target["name"], key, thing, (steps.INTERACT, ""))
                self.things[eid] = key
                return
        super().begin()

    def used(self, eid):
        if eid in self.things:
            self.things.clear()
            self.done()


steps.OWN[STEP] = Braziers
steps.OWN[10211, 302] = Portal
