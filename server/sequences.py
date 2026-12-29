"""Quest steps with lenses that have to be shot in the right order (docs/quests.md): the Vex portal in Efrideet's quest 20820, three times.

The level script has four lenses (Destructible) and four hints (SceneEffect) for each. A hint is at the place of a lens, but they are numbered
differently: so the hints say the order. That they light up one after the other, how fast, and that a wrong shot brings all lenses back is ours."""
import math
import time

import fights
import missions
import steps

# (quest, idx of the step) -> (level script, names of the lenses, names of the hints)
LENSES = {
    (20820, 20): ("Efrideet_Prequest_RSR", "^VEX透镜1-", "解谜提示特效1-"),
    (20820, 25): ("Efrideet_Prequest_RSR", "^VEX透镜2-", "解谜提示特效2-"),
    (20820, 26): ("Efrideet_Prequest_RSR", "^VEX透镜3-", "解谜提示特效3-"),
}
FIRST, NEXT, PAUSE = 2.0, 1.0, 4.0  # seconds: until the first hint, between two of them, and until they begin again


def order(things, hints):
    """The keys of the lenses in the order of the hints. things: {key: thing}, the lenses; hints: the hint effects."""
    spots = [fights.place(hint) for hint in sorted(hints, key=fights.name)]
    return [min(things, key=lambda key: math.dist(fights.place(things[key]), spot)) for spot in spots]


class Order(steps.Waves):
    def begin(self):
        script, lenses, self.hinted = LENSES[self.quest, self.param["idx"]]
        things = steps.level(script)
        self.script, self.hint = script, None
        self.hints = sorted((key for key, thing in things.items() if thing["Type"] == "SceneEffect" and fights.name(thing).startswith(self.hinted)),
                            key=lambda key: fights.name(things[key]))
        self.lay(script, lenses)
        found = {key: things[key] for key in self.targets.values()}
        self.right = order(found, [things[key] for key in self.hints]) if found else []
        if not found or sorted(self.right) != sorted(found):  # no level script (runtime/levels)
            for eid in self.laid:
                self.session.remove_entity(eid)
            self.targets, self.laid = {}, []
            return steps.Step.begin(self)
        self.later(FIRST, lambda: self.show(0))
        self.look()

    def show(self, number):
        """One hint after the other, only those of the lenses that are still to be shot."""
        self.hide()
        shot = len(self.right) - len(self.targets)
        number = max(number, shot)
        if not self.targets:
            return
        if number >= len(self.hints):
            return self.later(PAUSE, lambda: self.show(0))
        key, things = self.hints[number], steps.level(self.script)
        x, _, z = things[key]["Edit"].get("localDirection") or (0.0, 0.0, 0.0)
        self.hint = self.session.create_in_space("SceneEffect", {
            "belongEtsName": self.script, "entityKey": key, "instanceID": key, "rotation": [x, missions.turn(things, things[key]), z],
            "sceneEffectIDStr": things[key]["Property"].get("sceneEffectIDStr", ""), "createTime": time.time()}, fights.place(things[key]))
        self.quests.made.setdefault(self.quest, []).append(self.hint)
        self.later(NEXT, lambda: self.show(number + 1))

    def hide(self):
        if self.hint in self.session.guids:
            self.session.remove_entity(self.hint)
        self.hint = None

    def hit(self, eid):
        if eid not in self.targets:
            return False
        if self.targets[eid] == self.right[len(self.right) - len(self.targets)]:
            return super().hit(eid)
        self.lay(self.script, LENSES[self.quest, self.param["idx"]][1])
        return True


steps.OWN.update(dict.fromkeys(LENSES, Order))
