"""The public event of the Prime Servitor (PEC1E4, docs/publicevents.md), as two videos show it on live: some Vandals leave a charge, the players throw it
at the shield of the Servitor, and then they can shoot it. When it has lost half its health it flees and comes back with a new shield. Whoever destroys the
three Ether pumps before that one is broken makes the event heroic: then smaller Servitors hold the shield, and the charges are for them.
The charge is thrown as in Arsenal Unleashed (arsenal.py): a weapon with one shot, which the client reports as a hit."""
import math
import time

import carried
import fights
import frontlines
import steps

SCRIPT = "PEC1E4"
FORM = "10002"  # SkillLiteTransformData: "public event, to throw a ball"
PICK_UP = 10007  # InteractData: as for the other things to throw (orbs.py)
SHIELD, OPEN, SECOND, HEROIC, LAST = range(5)  # what they do: charges at the shield, shoot, charges and the pumps, the small ones, shoot
# The names in the level script
BOSS, CARRIERS, SMALL = "强化魔眼Boss正式", "持球暴徒", "白盾小魔眼"
HELPERS = "附带Dreg"
# All of this is ours: the videos do not show the numbers
THROW = 210004  # the skill of that form
HITS = 3  # charges that break a shield
FLEES = 0.5  # how much of its health it has when it flees
LINKED = 2  # smaller ones that hold its shield in the heroic form
AT_ONCE, AGAIN = 2, 4.0  # Vandals with a charge at the same time, and seconds until the next one comes
LEAVES, FLIES = 1.0, 3.0  # seconds after the throw: his own weapon is back; a hit does not count any more
TITLE = "The Eyesore"
TEXTS = {SHIELD: "Defeat the Vandals and throw their charges at the Prime Servitor.", OPEN: "Destroy the Prime Servitor.",
         HEROIC: "Throw charges at the small Servitors that hold the shield.", LAST: "Destroy the Prime Servitor."}


def plan():
    """{name: [(key, thing)]} of the level script, or None if something is missing."""
    found = {}
    for key, thing in steps.level(SCRIPT).items():
        for name in (BOSS, CARRIERS, SMALL, HELPERS):
            if thing["Type"] in ("Monster", "BatchSpawn") and fights.name(thing).startswith(name):
                found.setdefault(name, []).append((key, thing))
    return found if all(found.get(name) for name in (BOSS, CARRIERS, SMALL)) else None


class Servitor(carried.Carried):
    """For all who take part. targets: publicevents.Targets, the pumps."""
    SCRIPT, LOOKS, FORM, PICK_UP = SCRIPT, "PublicEventThrowBall", FORM, PICK_UP

    def __init__(self, found, front, targets):
        super().__init__(front)
        self.found, self.targets = found, targets
        self.stage, self.hits = SHIELD, 0
        self.boss, self.small, self.carriers = None, [], []  # the group of the boss, those of the small ones and of the Vandals
        self.flying = {}  # PublicEvents -> (numbers of the throw and of its bullets, since when the first one flies)
        self.turn, self.next = 0, 0.0
        self.known = set()  # the enemies that have left their charge

    # ---- enemies ----
    def come(self, one, name, number, seen=None):
        """One of these comes. Returns its group."""
        _, thing = self.found[name][number % len(self.found[name])]
        race = frontlines.crew(_, thing, "Fallen") or ["Common_Fallen_Dreg_Pistol"]
        return self.bring(one, race if name == HELPERS else [thing["PrefabID"]], fights.place(thing))

    @property
    def shielded(self):
        """The groups that a charge can hit now."""
        if self.stage in (SHIELD, SECOND):
            return [self.boss]
        return [group for group in self.small if self.health(group)[0] > 0 and group.members[0].immune] if self.stage == HEROIC else []

    def to(self, one, stage):
        self.stage, self.hits = stage, 0
        one.session.log(f"public event: the Servitor, stage {stage}")
        self.protect(self.boss, stage not in (OPEN, LAST))
        self.boss.members[0].least = FLEES * self.health(self.boss)[1] if stage == OPEN else 0.0
        if stage == HEROIC:
            self.small = [self.come(one, SMALL, number) for number in range(LINKED)]
            for group in self.small:
                self.protect(group, True)

    # ---- the charges ----
    def taken(self, one):
        self.flying.pop(one, None)

    def cast(self, one, skill, number):
        if skill == THROW and one in self.held and one not in self.flying:
            self.flying[one] = {number}, math.inf  # he can still aim

    def flies(self, one, source, number):
        """Something flies that comes from there. A charge has two bullets: itself, and its explosion."""
        if one in self.flying and source in self.flying[one][0]:
            self.flying[one] = {*self.flying[one][0], number}, min(self.flying[one][1], time.monotonic())

    def hit(self, one, eid, bullet=None):
        """Something of a player has hit something. Returns whether that is the business of this event only: nothing but a charge gets through a shield."""
        group = self.one_of([self.boss, *self.small], eid)
        if group is None:
            return False
        if one in self.flying and bullet in self.flying[one][0]:
            if group in self.shielded:
                self.flying[one][0].clear()  # it has done its work
                self.struck(one, group)
            return True
        return group.members[0].immune

    def struck(self, one, group):
        if self.stage == HEROIC:
            self.protect(group, False)  # now they can shoot it
            return
        self.hits += 1
        if self.hits >= HITS:
            self.to(one, OPEN if self.stage == SHIELD else LAST)

    # ---- how it goes ----
    def tick(self, one, now):
        """For all, by the one who leads. Returns whether the event is won."""
        if self.front.waiting:  # the last one who had them on his screen has gone (Fights.pass_on): for the others it begins again
            self.boss, self.small, self.carriers, self.front.waiting = None, [], [], []
        if not self.boss:
            self.boss = self.come(one, BOSS, 0)
            self.to(one, SHIELD)
        left, full = self.health(self.boss)
        if left <= 0:
            return True
        if self.stage == OPEN and left <= FLEES * full + 1.0:
            self.to(one, SECOND)
        elif self.stage == SECOND and len(self.targets.broken) == self.targets.total:
            one.heroic()
            self.to(one, HEROIC)
        elif self.stage == HEROIC and not any(self.health(group)[0] > 0 for group in self.small):
            self.to(one, LAST)
        for group in self.carriers:
            for enemy in group.members:
                if enemy.eid not in self.known and group.owner.monsters.get(enemy.eid, 0) <= 0:
                    self.known.add(enemy.eid)
                    self.next = now + AGAIN
                    self.drop(enemy.pos, now)
        self.rot(now)
        self.carriers = [group for group in self.carriers if self.health(group)[0] > 0]
        if self.shielded and now >= self.next and len(self.carriers) + len(self.lying) + len(self.held) < AT_ONCE:
            self.carriers.append(self.come(one, CARRIERS, self.turn))
            if self.turn % 2 == 0 and HELPERS in self.found:
                self.come(one, HELPERS, self.turn // 2)
            self.turn, self.next = self.turn + 1, now + AGAIN / 2
        return False

    def look(self, one, now):
        """What one player has of it on his screen."""
        if not one.takes_part():
            return self.leave(one)
        self.show(one, now)
        if one not in self.held and one in self.flying and now > self.flying[one][1] + FLIES:
            del self.flying[one]
        if self.stage == SECOND:
            return self.targets.tick(one)
        for eid in one.targets:
            one.session.remove_entity(eid)
        one.targets.clear()
        count, total = (self.hits, HITS) if self.stage == SHIELD else (LINKED - sum(self.health(group)[0] > 0 for group in self.small), LINKED) if self.stage == HEROIC else (0, 0)
        one.mark(TEXTS[self.stage], title=TITLE, count=count, total=total)

    def tired(self, one, now):
        return super().tired(one, now) or one in self.flying and now > self.flying[one][1] + LEAVES

    def leave(self, one):
        super().leave(one)
        self.flying.pop(one, None)
