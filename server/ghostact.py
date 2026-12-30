"""A quest step in which the player's Ghost works on a machine (docs/quests.md): in 20106 it clears the interference in the data centre.

The client has a kind of thing for that, InteractGhostActEntity, and shows the Ghost at its work while the player uses it. The step does not name
the thing, which is in its level script, at the place of the step. How long it takes is in there as well."""
import gate
import missions
import steps

ACTS = {(20106, 38): ("Tan-2_Quest02_JSC", "机灵表演交互物")}  # (quest, idx) -> (level script, name of the thing)
KNOWS = "durationMultiInteracts", "textMultiInteracts", "iconMultiInteracts", "montMultiInteracts", "forceUseMultiData", "canClickCancel", "radarRange"


class Act(steps.Use):
    def begin(self):
        script, name = ACTS[self.quest, self.param["idx"]]
        things = {key: {**thing, "script": script} for key, thing in steps.level(script).items()}
        key = next((key for key, thing in things.items() if thing["Type"] == "InteractGhostActEntity" and thing["Edit"].get("editName") == name), None)
        if not key:  # no level script (runtime/levels)
            return steps.Step.begin(self)
        how, own = things[key].get("Interact", {}), things[key]["Property"]
        eid = self.session.create_in_space("InteractGhostActEntity", {
            **missions.ids(things, key), "charid": own.get("charid", ""), "Interact_cfgs": [gate.interact_cfg(steps.INTERACT, "")],
            **{f"Interact_{each}": how[each] for each in KNOWS if each in how}}, missions.place(things[key]))
        self.quests.made.setdefault(self.quest, []).append(eid)
        self.things[eid] = key


steps.OWN.update(dict.fromkeys(ACTS, Act))
