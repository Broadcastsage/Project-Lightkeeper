"""The wounded of 20412 (docs/quests.md): the player heals them with an ability of his character.

The step only waits for a signal of its level script. Where the three of them are is in there; what counts as healed is not. So this is ours: any of
the two abilities will do, whoever plays, and it helps everybody who is near enough."""
import math

import steps

WOUNDED = {(20412, 205): ("AttalQuest01", ["2-1_伤员1", "2-1_伤员2", "2-1_伤员3"])}
REACH = 12.0  # metres: they are 11 to 14 metres apart
SOON = 1.0  # seconds until it works


class Heal(steps.Step):
    left, added = {}, ()  # until it begins: the player may follow another quest

    def begin(self):
        import quests
        script, names = WOUNDED[self.quest, self.param["idx"]]
        self.left, self.added = {}, []  # who still needs help, and where he is; who was not there without this step
        for key, thing in steps.level(script).items():
            name = f"{script}_{key}"
            if thing["Edit"].get("editName") not in names or name not in quests.characters():
                continue
            who = quests.characters()[name]
            if not self.quests.character(name) and (eid := self.session.create_character(who, quest=True)):
                self.session.free.add(eid)
                self.quests.people[eid] = name
                self.added.append(eid)
            self.left[name] = who["position"]
        if not self.left:  # no level script (runtime/levels)
            super().begin()

    def helped(self):
        """The player uses an ability."""
        near = [name for name, place in self.left.items() if math.dist(place, self.session.position) < REACH]
        for name in near:
            del self.left[name]
        if near:
            self.session.log(f"quest {self.quest}: {len(near)} healed, {len(self.left)} left")
            if not self.left:
                self.later(SOON, self.done)

    def leave(self):
        super().leave()
        for eid in self.added:
            if self.quests.people.pop(eid, None):
                self.session.remove_entity(eid)


steps.OWN.update(dict.fromkeys(WOUNDED, Heal))
