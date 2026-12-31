"""The public event of the Prime Servitor (PEC1E4, docs/publicevents.md), as two videos show it on live: some Vandals leave a charge, the players throw it
at the shield of the Servitor, and then they can shoot it. When it has lost half its health it flees and comes back with a new shield. Whoever destroys the
three Ether pumps before that one is broken makes the event heroic: then smaller Servitors hold the shield, and the charges are for them.
The charge is thrown as in Arsenal Unleashed (arsenal.py): a weapon with one shot, which the client reports as a hit."""
import math
import time

import combat
import fights
import frontlines
import steps
import strikes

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
LIES = 45.0  # seconds that a charge stays there
HOLDS = 30.0  # seconds that somebody can hold one
REACH = 5.0  # metres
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


class Charge:
    """One that lies there. Each client has a thing of its own for it; whoever is first takes it."""
    def __init__(self, spot, until):
        self.spot, self.until, self.things = spot, until, {}  # things: PublicEvents -> entity


class Servitor:
    """For all who take part (publicevents.Event). one: the PublicEvents of a player."""
    def __init__(self, found, front, pumps):
        self.found, self.front, self.pumps = found, front, pumps  # pumps: publicevents.Targets
        self.stage, self.hits = SHIELD, 0
        self.boss, self.small, self.carriers = None, [], []  # the group of the boss, those of the small ones and of the Vandals
        self.charges, self.held, self.flying = [], {}, {}  # held: PublicEvents -> (entity, slot of his own weapon, until when); flying: -> (numbers of the throw and of its bullets, since when the first one flies)
        self.turn, self.next = 0, 0.0
        self.known = set()  # the enemies that have left their charge

    # ---- enemies ----
    def come(self, one, name, number, seen=None):
        """One of these comes. Returns its group."""
        _, thing = self.found[name][number % len(self.found[name])]
        race = frontlines.crew(_, thing, "Fallen") or ["Common_Fallen_Dreg_Pistol"]
        group = one.session.enemies.come(None, race if name == HELPERS else [thing["PrefabID"]], fights.place(thing), 0.0, None, {})
        one.session.camps.share(group, one.field)
        self.front.crowds.append(group)
        return group

    @staticmethod
    def health(group):
        """(how much it has, how much of that is all). Some time after its death it is not in the group any more."""
        if not group.members:
            return 0, 1.0
        enemy, owner = group.members[0], group.owner
        return owner.monsters.get(enemy.eid, 0), max(1.0, owner.full.get(enemy.eid) or 1.0)

    @staticmethod
    def protect(group, on):
        """The client writes IMMUNE at its hits."""
        for enemy in group.members:
            enemy.immune = on
            group.owner.set_props(enemy.eid, {"protectedParts": dict.fromkeys(("all", "body", *combat.weak_spots(enemy.prefab_id)), int(on))})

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
    def used(self, one, eid):
        """He takes one. Says whether it was one of them."""
        charge = next((charge for charge in self.charges if charge.things.get(one) == eid and eid), None)
        if not charge:
            return False
        session = one.session
        if (one in self.held or session.combat.dead or strikes.HAND in session.ammo or not one.takes_part()
                or math.dist(session.position, charge.spot) > REACH):
            return True
        own = strikes.arm(session, FORM, eid, {"belongEtsName": SCRIPT, "entityType": "InteractWeaponEntity", "entityKey": ""}, loaded=True)
        if own is None:
            return True
        self.held[one] = eid, own, time.monotonic() + HOLDS
        self.flying.pop(one, None)
        session.set_props(eid, {"Interact_num": 0, "GuideUI_visible": 0, "visible": False})
        charge.things.pop(one)
        self.away(charge)
        return True

    def away(self, charge):
        for one, eid in charge.things.items():
            one.session.remove_entity(eid)
        self.charges.remove(charge)

    def put_down(self, one):
        """His own weapon again."""
        if one not in self.held:
            return
        session, (eid, own, _) = one.session, self.held.pop(one)
        weapon = session.ammo.get(strikes.HAND)
        strikes.disarm(session, FORM, own)
        if weapon:
            for path, value in ((["Equip_weaponUid", strikes.HAND], ""), (["Equip_showWeaponItems", strikes.HAND], None), (["Backpack_weaponData", weapon[0]], None)):
                session.set_attr(session.avatar_id, path, value)
        session.remove_entity(eid)

    def thrown(self, one, number):
        if one in self.held and one not in self.flying:
            self.flying[one] = {number}, math.inf  # he can still aim

    def flies(self, one, source, number):
        """Something flies that comes from there. A charge has two bullets: itself, and its explosion."""
        if one in self.flying and source in self.flying[one][0]:
            self.flying[one] = {*self.flying[one][0], number}, min(self.flying[one][1], time.monotonic())

    def hit(self, one, eid, bullet=None):
        """Something of a player has hit something. Returns whether that is the business of this event only: nothing but a charge gets through a shield."""
        group = next((group for group in [self.boss, *self.small] if group and any(eid in (enemy.eid, *(part.eid for part in enemy.parts)) for enemy in group.members)), None)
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
        elif self.stage == SECOND and len(self.pumps.broken) == self.pumps.total:
            one.heroic()
            self.to(one, HEROIC)
        elif self.stage == HEROIC and not any(self.health(group)[0] > 0 for group in self.small):
            self.to(one, LAST)
        for group in self.carriers:
            for enemy in group.members:
                if enemy.eid not in self.known and group.owner.monsters.get(enemy.eid, 0) <= 0:
                    self.known.add(enemy.eid)
                    self.next = now + AGAIN
                    self.charges.append(Charge(tuple(enemy.pos), now + LIES))
        for charge in [charge for charge in self.charges if now > charge.until]:
            self.away(charge)
        self.carriers = [group for group in self.carriers if self.health(group)[0] > 0]
        if self.shielded and now >= self.next and len(self.carriers) + len(self.charges) + len(self.held) < AT_ONCE:
            self.carriers.append(self.come(one, CARRIERS, self.turn))
            if self.turn % 2 == 0 and HELPERS in self.found:
                self.come(one, HELPERS, self.turn // 2)
            self.turn, self.next = self.turn + 1, now + AGAIN / 2
        return False

    def look(self, one, now):
        """What one player has of it on his screen."""
        if not one.takes_part():
            return self.leave(one)
        for charge in self.charges:
            if one not in charge.things:
                x, y, z = charge.spot
                charge.things[one] = one.session.create_in_space("InteractWeaponEntity", {
                    "sunshinePrefabID": "PublicEventThrowBall", "belongEtsName": SCRIPT, "createTime": time.time(), "GuideUI_visible": 1,
                    **strikes.usable(PICK_UP, 0, None, pickUpLiteTransformID=int(FORM))}, (x, y + 0.5, z))
        if one in self.held:
            if one.session.combat.dead or strikes.HAND not in one.session.ammo or now > self.held[one][2] or one in self.flying and now > self.flying[one][1] + LEAVES:
                self.put_down(one)
        elif one in self.flying and now > self.flying[one][1] + FLIES:
            del self.flying[one]
        if self.stage == SECOND:
            return self.pumps.tick(one)
        for eid in one.targets:
            one.session.remove_entity(eid)
        one.targets.clear()
        count, total = (self.hits, HITS) if self.stage == SHIELD else (LINKED - sum(self.health(group)[0] > 0 for group in self.small), LINKED) if self.stage == HEROIC else (0, 0)
        one.mark(TEXTS[self.stage], title=TITLE, count=count, total=total)

    def leave(self, one):
        """He does not take part any more."""
        self.put_down(one)
        self.flying.pop(one, None)
        for charge in self.charges:
            if eid := charge.things.pop(one, None):
                one.session.remove_entity(eid)
