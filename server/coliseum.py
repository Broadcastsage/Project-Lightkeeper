"""The last fight of the strike "Coliseum" (dungeon 998501, level script `Strike5`): a War Beast in the arena of the Cabal, and its tamer.

Nobody has recorded it. What is known is from the client:
- The commentator's lines (DialogData, game_Strike_Strike5_Strike05_part7_1 to 10) say what happens: the champion and his War Beast are welcomed,
  the beast begins, "The War Beast stepped into a trap! Let's see if the Lightbearer can seize the opportunity!", "The Beast Tamer has joined the
  Combat!", and each of the two falls by itself.
- CabalTrap.OnEnterTrigger tells the server (ReqEntityEnterClientRadar) when that beast, and nobody else, steps into one of the three traps.
- The beast has five weak spots of its own, the legs and the tail (MonsterWeakSpotData, Strike5Boss_WeakSpot_*), which are shut at first.
- The level script names who stands on the terraces in which phase, on the left, on the right and in the middle, and a round of War Beasts.
Ours are the numbers below: when a phase begins, how long a trap holds the beast, and that its weak spots are open just then."""
import math
import re
import time

import combat
import missions
import shields
import walker

SCRIPT = "Strike5"
LINE = "game_Strike_Strike5_Strike05_part7_"
WELCOME, BEGINS, TRAPPED, BEAST_FALLS, TAMER_FALLS, JOINS, ENDS = (LINE + str(number) for number in (1, 2, 3, 4, 5, 8, 10))
BEAST, TAMER, CAGE = "战兽", "驯兽大师", "Strike5BOSS战牢笼模型"
DOOR, BACK, CENTRE = "阶段复活点-7", "阶段复活点-8", "入场雷达"  # the way in; where he comes back; the middle of the arena
SPOTS = "Strike5Boss_WeakSpot_"
TRAP = re.compile(r"陷阱\d$")
SHUT, OPEN = 1, 2  # Status_state (UConst.SceneEntityStatus: NOT_ACTIVE, ACTIVE) of a trap and of the cage
FAR = 90.0  # metres from the middle; the other fights of the strike have traps, too
# Who comes in a phase, group by group. "Phase 3, first round of beasts", then left, right and middle, and those that take their place
PHASES = [("阶段一-",)], [("阶段二-",)], [("阶段三-一轮狗-",), ("阶段三-左场-", "阶段三-右场-", "阶段三-中场-"),
                                         ("阶段三-左场补-", "阶段三-右场补-", "阶段三-中场补-")]
# what the two have left when the second and the third phase begin: 1 is both unhurt, 0.5 one of them
SECOND, THIRD = 0.75, 0.4
FEW = 3  # when no more of a group are left, the next one comes
HOLDS, RESTS = 8.0, 25.0  # seconds that a trap holds the beast, and until the trap is open again


def named(things):
    """What is in the arena: its name -> its key in the level script."""
    names = {key: (thing.get("Edit") or {}).get("editName") or key for key, thing in things.items() if missions.place(thing)}
    x, _, z = missions.place(next(things[key] for key, name in names.items() if name == TAMER))
    return {name: key for key, name in names.items() if abs(missions.place(things[key])[0] - x) < FAR and abs(missions.place(things[key])[2] - z) < FAR}


def traps(things, names):
    """Only the traps that the final arena opens, not the cage or earlier traps."""
    return [key for name, key in names.items() if TRAP.match(name) and things[key]["Type"] == "CabalTrap"]


def enemy(things, key):
    return things[key]["PrefabID"], tuple(missions.place(things[key])), missions.turn(things, things[key])


def story(plan, things):
    """The course of the strike (missions.plan) with this fight at its end."""
    here = named(things)
    door = next(key for key, thing in things.items() if (thing.get("Edit") or {}).get("editName") == DOOR)
    last = next(number for number, step in enumerate(plan) if "back" in step and step["back"][0] == tuple(missions.place(things[door])))
    back = tuple(missions.place(things[here[BACK]])), math.radians(missions.turn(things, things[here[BACK]]))
    floor = back[0][1] - missions.FALL
    return plan[:last + 1] + [
        {"go": missions.GO, "at": back[0], "range": 9, "back": back, "floor": floor},
        {"go": missions.GO, "at": tuple(missions.place(things[here[BEAST]])), "range": 45.0, "lines": [(0.5, WELCOME)], "floor": floor,
         "sets": [(here[CAGE], SHUT), *((key, OPEN) for key in traps(things, here))]},
        {"fight": missions.FIGHT, "enemies": [enemy(things, here[BEAST])], "arena": True, "lines": [(0.5, BEGINS)]}]


class Arena:
    """This fight, for a session's player."""
    def __init__(self, session, acts):
        self.session, self.acts, self.things = session, acts, missions.script(session.dungeon)
        self.names = named(self.things)
        self.traps = traps(self.things, self.names)
        self.beast, self.tamer = session.fight[0], None
        self.phase, self.groups = 0, []  # and who has yet to come
        self.held, self.broken = False, set()  # whether the beast is in a trap; its weak spots that are none any more
        self.bears = {}  # how much more each of them takes
        self.closed = {}  # traps that have closed
        acts.set(self.names[CAGE], OPEN)
        self.next()

    def left(self, monster, hp):
        """What the two have left together, now that this one has so much."""
        full, now = self.session.full, {**self.session.monsters, monster: hp}
        return sum(1.0 if eid is None else now.get(eid, 0.0) / full.get(eid, 1.0) for eid in (self.beast, self.tamer)) / 2

    def next(self):
        self.groups += PHASES[self.phase]
        self.phase += 1
        if self.phase == 2:
            self.join()
        self.fill()

    def join(self):
        """The tamer comes. From here on the fight is over when both are dead."""
        session = self.session
        self.tamer = session.enter([enemy(self.things, self.names[TAMER])])[0]
        session.fight.append(self.tamer)
        self.acts.bar(self.tamer)
        session.say(JOINS)

    def fill(self):
        """The next group, if there are only a few left of the last one."""
        session = self.session
        if self.groups and sum(session.monsters.get(eid, 0) > 0 for eid in session.helpers) <= FEW:
            begins = self.groups.pop(0)
            session.reinforce([enemy(self.things, key) for name, key in sorted(self.names.items()) if name.startswith(begins)])

    def hurt(self, monster, hp):
        """One of the two has only so much health left, perhaps none."""
        while self.phase < len(PHASES) and self.left(monster, hp) <= (SECOND, THIRD)[self.phase - 1]:
            self.next()

    def gone(self, monster):
        """Somebody is dead."""
        if monster == self.beast:
            self.session.say(BEAST_FALLS)
        elif monster == self.tamer:
            self.session.say(TAMER_FALLS)
        if not any(self.session.monsters.get(eid, 0) > 0 for eid in (self.beast, self.tamer)):
            self.groups.clear()
            self.session.say(ENDS)
        self.fill()

    # ---- the traps ----
    def steps_in(self, trap, who):
        """The client says that somebody is in a trap."""
        session = self.session
        key = next((key for key in self.traps if key in self.acts.scene and self.acts.scene[key] == trap), None)
        if key is None or key in self.closed or who != self.beast or self.held or session.monsters.get(self.beast, 0) <= 0:
            return
        beast = session.enemies.find(self.beast)
        self.closed[key], self.held, beast.dazed = True, True, time.monotonic() + HOLDS
        self.acts.set(key, SHUT)
        beast.strike = []  # a blow that comes after this is an error for the client
        session.enemies.stop(beast, True)
        session.entity_call("State.HandleFromRPC", shields.DAZED, {}, eid=self.beast)
        self.show(walker.OPEN)
        session.say(TRAPPED)
        session.later(HOLDS, session.step, self.free)
        session.later(RESTS, session.step, lambda: self.closed.pop(key, None) and self.acts.set(key, OPEN))

    def free(self):
        self.held = False
        if self.session.monsters.get(self.beast, 0) > 0:
            self.session.enemies.find(self.beast).dazed = 0.0
            self.session.entity_call("State.HandleFromRPC", shields.AWAKE, {}, eid=self.beast)
            self.show(walker.SHUT)

    def spots(self):
        """Its legs and its tail. It has one like that of any War Beast besides."""
        return {name: spot for name, spot in combat.weak_spots(self.session.enemies.find(self.beast).prefab_id).items() if name.startswith(SPOTS)}

    def show(self, state):
        for name in self.spots().keys() - self.broken:
            self.session.set_attr(self.beast, ["WeakSpot_weakSpotData", name, "state"], state)

    def shut(self):
        """The weak spots of the beast where a hit is like any other."""
        return self.broken if self.held else self.spots().keys()

    def struck(self, name, amount):
        """What a hit costs the beast. name: the weak spot that it has hit, or None."""
        spot = self.spots().get(name)
        if not spot or name in self.shut():
            return amount
        amount *= 1 + spot["hitRatio"]
        self.bears[name] = self.bears.get(name, spot["healthRate"] * self.session.full[self.beast]) - amount
        if self.bears[name] <= 0:
            self.broken.add(name)
            self.session.set_attr(self.beast, ["WeakSpot_weakSpotData", name, "state"], walker.BROKEN)
        return amount


class Handlers:
    def cs_ReqEntityEnterClientRadar(self, eid, who, *rest):
        """CabalTrap: somebody has stepped into it."""
        if self.acts.arena:
            self.acts.arena.steps_in(eid, who.encode() if isinstance(who, str) else who)
