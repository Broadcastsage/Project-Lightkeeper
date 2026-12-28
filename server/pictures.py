"""Quest steps in which the player finds the spot from where two halves look like one picture (docs/quests.md): Estela's quest 20812, three times.

It is a SceneEffectJigsawPuzzleEntity, as in the mission "Final Choice" (courses.py). The client compares where the halves are on the screen, and
calls Finish when they meet. The server only puts them there, answers with isFinish, and goes on."""
import time

import missions
import steps

# (quest, idx of the step) -> (level script, name of the picture, what one stands on to see it). Put together from the places: ours
PICTURES = {
    (20812, 30): ("Estela_Quest01_RSR", "特效拼图解谜1", "解谜用垫脚物1"),
    (20812, 31): ("Estela_Quest01_RSR", "特效拼图解谜2", "解谜用垫脚物2"),
    (20812, 32): ("Estela_Quest01_RSR", "特效拼图解谜3", "解谜用垫脚物3"),
}
PLACES = ("translation", "position", "rotation", "direction")  # what create_in_space says
SHOWN = 2.0  # seconds that the whole picture stays, as in the mission; ours


class Look(steps.Step):
    picture = None

    def begin(self):
        script, name, stand = PICTURES[self.quest, self.param["idx"]]
        things = {key: {**thing, "script": script} for key, thing in steps.level(script).items()}
        named = {thing["Edit"].get("editName"): key for key, thing in things.items()}
        whole = named.get(name)
        halves = [things[whole]["Property"].get(side) for side in ("leftEff", "rightEff")] if whole else []
        if not halves or not all(key in things for key in halves):  # no level script (runtime/levels)
            return super().begin()
        for key in ([named[stand]] if stand in named else []) + halves:
            self.put(things, key)
        self.picture = self.put(things, whole, isFinish=False)

    def put(self, things, key, **more):
        known = {name: value for name, value in things[key]["Property"].items() if value not in (None, "", [], {}) and name not in PLACES}
        eid = self.session.create_in_space(things[key]["Type"], {**known, **missions.ids(things, key), "createTime": time.time(), **more},
                                           missions.place(things[key]))
        self.quests.made.setdefault(self.quest, []).append(eid)  # they go with the step
        return eid

    def solve(self, eid):
        """The client says that the two halves fit together."""
        if self.picture and eid == self.picture:
            self.picture = None
            self.session.set_props(eid, {"isFinish": True})
            self.later(SHOWN, self.done)


steps.OWN.update(dict.fromkeys(PICTURES, Look))
