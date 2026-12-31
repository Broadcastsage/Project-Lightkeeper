"""The public event of the Hive (PE1, docs/publicevents.md), as a video of live shows it: three circles to hold. When one is at 40 percent a Knight with a
sword comes, and one with a shield. The sword stays when its Knight is dead, and breaks the shield of the other one. All three sword Knights dead before the
last circle is full: crystals show up, and whoever shoots them makes the event heroic. At the end comes the Wizard."""
import math

import carried
import fights
import frontlines
import steps
import surprises

SCRIPT = "PE1"
CIRCLES, BOSS = range(2)
SWORD = 0.4  # how much of a circle brings the Knights: "all you need is 40"
# The rest is ours: the video does not say it
SECONDS = 30.0  # to fill a circle
NEAR = 15.0  # metres from a circle at which enemies attack who stands there
WAVE, MOST = 8.0, 6  # seconds between two groups that attack, and how many of these enemies there are at most
TITLE = "Hive Invasion"
TEXTS = ("Hold the circles. Defeat all three sword Knights before the last one is full for Heroic.",
         "Shoot the crystals before the last circle is full for Heroic.", "Defeat the Wizard.")
WIZARD = "New 育雏者1"


def number(thing):
    """1 to 3: the circle to which something in the level script belongs."""
    return int(fights.name(thing)[-1])


def plan():
    """What the level script has: {what: {number: thing} or [things]}, or None if something is missing."""
    things = {key: thing for key, thing in steps.level(SCRIPT).items() if thing["Type"] in ("Monster", "BatchSpawn", "CombatDestructible")}
    parent = {key: fights.name(steps.level(SCRIPT).get(thing["Edit"].get("parent")) or {}) for key, thing in things.items()}
    names = {(parent[key], fights.name(thing)): thing for key, thing in things.items()}
    found = {
        "swords": {n: names.get(("Spawner", f"克洛塔之刃_{n}")) for n in (1, 2, 3)},
        "shields": {n: names.get(("机制怪", f"克洛塔之盾{'ABC'[n - 1]}")) for n in (1, 2, 3)},
        "first": {n: names.get(("", f"初始刷怪{n}")) for n in (1, 2, 3)},
        "thralls": {n: [thing for (above, name), thing in sorted(names.items()) if above == "Spawner" and name.startswith(f"{n}-thrall")] for n in (1, 2, 3)},
        "wizard": names.get(("【BOSS遭遇战】", WIZARD)),
        "guards": [thing for (_, name), thing in sorted(names.items()) if name.startswith("B1-随从")],
        "elite": [names.get(("怪物-机制", f"克洛塔之刃_{n}")) for n in (1, 2, 3)]}
    return found if found["wizard"] and all(all(found[what].values()) for what in ("swords", "shields", "first", "thralls")) and all(found["elite"]) else None


class Hive(carried.Carried):
    """For all who take part. pads: publicevents.Detonators, targets: publicevents.Targets, the crystals."""
    SCRIPT, LOOKS, FORM, PICK_UP = SCRIPT, "Pe_SwordRelic", "10005", 204  # as in Shifting Gates (surprises.py)
    HOLDS = 40.0

    def __init__(self, found, front, pads, targets):
        super().__init__(front)
        self.found, self.pads, self.targets = found, pads, targets
        self.pads.seconds, self.pads.quiet, self.targets.quiet = SECONDS, True, True
        self.stage, self.begun = CIRCLES, False
        self.swords, self.shields, self.slain = {}, {}, {}  # number of the circle -> group; slain: -> where its sword Knight has died
        self.crystals = False  # whether they are there
        self.turn, self.next, self.wizard = 0, 0.0, None

    # ---- enemies ----
    def come(self, one, thing):
        prefabs = [thing["PrefabID"]] if thing["Type"] == "Monster" else frontlines.crew(None, thing, "Hive") or ["Common_Hive_Acolyte_Shredder_Normal"]
        return self.bring(one, prefabs, fights.place(thing))

    def full(self, key):
        """How much of a circle is done, 0 to 1."""
        return 1.0 if key in self.pads.claimed else min(1.0, self.pads.progress.get(key, 0.0) / SECONDS)

    def knights(self, one, circle):
        self.swords[circle] = self.come(one, self.found["swords"][circle])
        self.shields[circle] = self.come(one, self.found["shields"][circle])
        self.protect(self.shields[circle], True)

    def attack(self, one, now):
        """Enemies come to the circle where somebody stands."""
        if now < self.next:
            return
        for key, thing in self.pads.sites.items():
            near = any(player.session.position and math.dist(player.session.position, fights.place(thing)) < NEAR for player in self.front.people if player.takes_part())
            if near and self.full(key) < 1.0 and len(one.alive()) < MOST + len(self.swords) + len(self.shields):
                groups = self.found["thralls"][number(thing)]
                self.come(one, groups[self.turn % len(groups)])
                self.turn, self.next = self.turn + 1, now + WAVE

    # ---- the sword ----
    def shielded(self, circle):
        group = self.shields.get(circle)
        return bool(group and self.health(group)[0] > 0 and group.members[0].immune)

    def leave_swords(self, now):
        for circle, group in self.swords.items():
            if circle not in self.slain and self.health(group)[0] <= 0:
                self.slain[circle] = tuple(group.members[0].pos if group.members else group.points[0])
                self.drop(self.slain[circle], now)
        self.rot(now)
        if not self.lying and not self.held:  # nothing else hurts a Knight with a shield: another sword, where the first one was
            if spot := next((spot for circle, spot in self.slain.items() if self.shielded(circle)), None):
                self.drop(spot, now)

    def hit(self, one, eid, blow=None):
        """Something of a player has hit something. Returns whether that is the business of this event only."""
        group = self.one_of(self.shields.values(), eid)
        if group is None or not group.members[0].immune:
            return False
        if one in self.held and one.session.abilities.skills.get(blow) in surprises.BLOWS:
            self.protect(group, False)  # from now on everything hurts it, this blow too
            return False
        return True

    # ---- how it goes ----
    def tick(self, one, now):
        """For all, by the one who leads. Returns whether the event is won."""
        if self.front.waiting:  # who had the enemies on his screen has gone (Fights.pass_on): those that were alive come again
            self.front.waiting, self.wizard = [], None
            self.swords, self.shields = {}, {}
        if self.stage == BOSS:
            self.leave_swords(now)
            return self.fight(one)
        if not self.begun:
            self.begun = True
            for thing in self.found["first"].values():
                self.come(one, thing)
        for key, thing in self.pads.sites.items():
            circle = number(thing)
            if self.full(key) >= SWORD and circle not in self.swords and circle not in self.slain:
                self.knights(one, circle)
        self.leave_swords(now)
        self.attack(one, now)
        self.crystals = self.crystals or len(self.slain) == len(self.found["swords"])
        if self.crystals and len(self.targets.broken) == self.targets.total:
            one.heroic()
            self.stage = BOSS
        elif len(self.pads.claimed) == len(self.pads.sites):
            self.stage = BOSS
        if self.stage == BOSS:
            one.session.log(f"public event: the Wizard, heroic {one.hero}")
        return False

    def fight(self, one):
        if not self.wizard:
            self.wizard = self.come(one, self.found["wizard"])
            for thing in [*self.found["guards"], *(self.found["elite"] if one.hero else ())]:
                self.come(one, thing)
        return self.health(self.wizard)[0] <= 0

    def look(self, one, now):
        """What one player has of it on his screen."""
        if not one.takes_part():
            one.unmark()
            return self.leave(one)
        self.show(one, now)
        if self.stage == CIRCLES:
            self.pads.tick(one, now)
            if self.crystals:
                self.targets.tick(one)
                return one.mark(TEXTS[1], title=TITLE, count=len(self.targets.broken), total=self.targets.total)
            return one.mark(TEXTS[0], title=TITLE, count=len(self.slain), total=len(self.found["swords"]))
        for eid in (*one.targets, *(point.eid for point in one.points.values())):
            one.session.remove_entity(eid)
        one.targets.clear()
        one.points.clear()
        one.mark(TEXTS[2], title=TITLE, total=0)
