"""Quest steps in which the player cracks a terminal (docs/quests.md): the puzzles of the client (MiniGameData, kinds "Light" and "Ring").

The client has the whole puzzle. It opens the one that the player's property MiniGame_cur names, and says when it is solved
(MiniGame.CompleteMiniGame) or left (MiniGame.CancelMiniGame). A puzzle has up to three parts, and the server names one after the other."""
import time

import fights
import missions
import steps
import strikes

LIGHT = "Light"
INTERACT = 99  # InteractData: "Interact"
# (quest, idx of the step) -> (level script, name of the thing to use, [(kind, puzzle, its parts)]). By the places, and by the look of the
# puzzle: 6 is the one with the "saladin" look. That the last terminal of 10168 wants two puzzles is because two things are at its place.
# 20801 has three terminals, one after the other, and 7 is the one with three parts that no other place claims: that each has one part is a guess
HACKS = {
    (10168, 25): ("PQDataCenter", "小游戏prefab-大关1", [(LIGHT, 1, (1, 2))]),
    (10168, 26): ("PQDataCenter", "小游戏prefab-大关2", [(LIGHT, 2, (1, 2))]),
    (10168, 22): ("PQDataCenter", "小游戏prefab-大关3", [(LIGHT, 3, (1, 2)), (LIGHT, 4, (1,))]),
    (10192, 13): ("NPQ_06_02", "小游戏交互物", [(LIGHT, 6, (1, 2, 3))]),
    (20801, 11): ("Ikora_Quest01_OldCity", "解密交互1", [(LIGHT, 7, (1,))]),
    (20801, 18): ("Ikora_Quest01_OldCity", "解密交互2", [(LIGHT, 7, (2,))]),
    (20801, 30): ("Ikora_Quest01_OldCity", "解谜交互3", [(LIGHT, 7, (3,))]),
}
NOTHING = {"type": "", "step": 0, "subStep": 0}


class Hack(steps.Step):
    terminal, at = None, None  # the thing to use; the part that he is at while a puzzle is open

    def begin(self):
        script, name, puzzles = HACKS[self.quest, self.param["idx"]]
        self.parts = [(kind, number, part) for kind, number, parts in puzzles for part in parts]
        self.solved = 0  # he goes on where he has stopped; ours
        key, thing = next(((key, thing) for key, thing in steps.level(script).items() if fights.name(thing) == name), (None, None))
        if not thing:  # no level script (runtime/levels)
            return super().begin()
        self.terminal = self.session.create_in_space(thing["Type"], {
            "belongEtsName": script, "entityKey": key, "instanceID": key, "charid": thing["Property"].get("charid") or "", "createTime": time.time(),
            "scaleVec3": thing["Property"].get("scaleVec3") or [1.0, 1.0, 1.0], "rotation": thing["Edit"].get("localDirection") or [0.0, 0.0, 0.0],
            "curAvatars": [], **strikes.usable(INTERACT, 0, None)}, missions.place(thing))
        self.quests.made.setdefault(self.quest, []).append(self.terminal)
        self.things = {self.terminal: key}

    def used(self, eid):
        if self.at is None:
            self.open(self.solved)

    def open(self, number):
        """The client opens this part of the puzzle, or closes it (None)."""
        self.at = number
        who, now = self.session.avatar_id, NOTHING if number is None else dict(zip(NOTHING, self.parts[number]))
        # whose puzzle it is comes last: the client looks at the others as soon as it knows that
        for field, value in (*now.items(), ("fromEntityId", "" if number is None else self.terminal.decode())):
            self.session.set_attr(who, ["MiniGame_cur", field], value)

    def complete(self, thing, *part):
        if self.at is None or thing != self.terminal.decode() or part != self.parts[self.at]:
            return
        self.solved += 1
        if self.solved < len(self.parts):
            return self.open(self.solved)
        self.open(None)
        self.done()

    def cancel(self, thing):
        if self.at is not None and thing == self.terminal.decode():
            self.open(None)

    def leave(self):
        if self.at is not None:
            self.open(None)
        super().leave()


steps.OWN.update(dict.fromkeys(HACKS, Hack))
