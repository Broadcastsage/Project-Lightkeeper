"""What the skills of artifacts and of their attributes do in a fight (docs/upgrades.md).

Which ones a character has, and their levels, is in artifacts.py (skills, suits). Their numbers for each level are in SkillLiteParamData
("Artifact_Att_1671_ratio_1"). What a skill does is from its name in SkillInfo, the notes of its numbers and its English text, which the running
game has (docs/upgrades.md, also for those that are not here).

Ours: that everything which makes a hit stronger is added up, and everything that makes one weaker, and all that OURS says."""
import collections
import math
import random
import time

import abilities
import artifacts
import cn_tarik
import combat
import shields
import weaponry

NEVER = -math.inf
STANDING, MOVING, AIRBORNE = "standing", "moving", "airborne"
# OURS: metres that do not count as moving, seconds without a step until he stands, seconds between two parts of a healing, and how much of a
# hit gets through at least
STILL, STOPPED, STEP, LEAST = 0.1, 0.5, 1.0, 0.2
SNIPER, FARTHER = 20.0, 30.0  # metres, from the notes of 1671
# skill: (when, its number)
STRONGER = {1559: (AIRBORNE, "ratio"), 1562: (STANDING, "ratio_1"), 1567: (MOVING, "ratio")}  # every hit of his
GUNS = {1564: (AIRBORNE, "ratio_2")}  # only those of weapons. That he reloads faster is the client's part
SKILLS = {1565: (MOVING, "ratio")}  # only those of abilities
WEAKER = {1562: (STANDING, "ratio_2"), 1615: (STANDING, "ratio"), 1617: (AIRBORNE, "ratio"), 1677: (MOVING, "ratio")}  # hits that he takes
MOVEMENT = 1554, 1561, 1566, 2410  # they hold for a while after a movement ability
RESIST = 1554, 1682, 1963, 1965, 2408  # those that make hits hurt less for a while
GAINED = {1550: None, 1963: 2.0, 2408: None}  # what an Overshield brings when he gets one, and for how long; None: its number "duration"
MENDED, LOST, AFTER_FULL = 6.0, 0.2, 2.0  # from the texts: seconds that 1568 and 1569 hold; the part of his health that 1568 counts; the pace of 1560
RAGE, RAGES, RAGE_NEEDS = 2.0, 3, 0.3  # 1631: seconds between two losses, the most stacks, and the health that he must have (its text)
CRITICAL = 0.3  # OURS: with less than this share of his health he is critically wounded (1605)
BARRIER = 10.0  # metres (the text of 1613)
AILING = 20.0  # metres (the text of 1623)
PRECISE_NEAR = 20.0  # metres (the text of 1966)
BROKEN = {1526: "ratio", 1529: "ratio"}  # hits that he takes without a shield
SIGNATURE = ("activeSkill_1", "activeSkill_2")
ABILITIES = (*SIGNATURE, "superAbility")  # OURS: that the melee attack and the finisher are none
# After he has used one of these, for some seconds. skill: (which, its number, None: "duration" says how long)
CAST = {1540: (ABILITIES, None), 1563: (SIGNATURE, None), 1575: (ABILITIES, 10.0), 1584: (("superAbility",), None), 1672: (SIGNATURE, None)}
CAST_ALL, CAST_GUNS = (1575, 1584), (1540, 1563, 1672)  # stronger is everything, or only his weapons
KILLS = {1548: AIRBORNE, 1620: MOVING}  # a kill in that state heals
ELEMENTS = {1582: 1, 1578: 2, 1580: 3}  # one with this element (Arc, Solar, Void) heals, too
AT_ONCE = 0.1  # OURS: seconds between two kills of one shot (1683)
WARDS, FAR = 3, 15.0  # from the texts: stacks of 1676; metres of 1957
CLOSE, AGAIN = 15.0, 15.0  # metres, and seconds until 1663 heals again; both from the texts
CHAIN, WARDED = 6.0, 3.0  # seconds, from the texts of 1576 and 1634
STACKS, ARMORED, FADES = 3, 20, 1.0  # from the texts: of 1572; of 1604, and how many seconds until one is lost
HEALTH = {1556: -1, 1597: 1, 1593: -1}  # more or less of it in all, and which number says how much
SHIELD = {1556: 1, 1597: -1}
HEALTH_NUMBER, SHIELD_NUMBER = {1556: "ratio_1", 1597: "ratio_2", 1593: "ratio_1"}, {1556: "ratio_2", 1597: "ratio_1"}


class Feats:
    """Those of the character that a session's player is."""
    def __init__(self, session):
        self.session, self.levels = session, {}
        self.counted = True  # whether they counted when his health and shield were worked out
        self.reset()

    @staticmethod
    def now():
        return time.monotonic()

    def reset(self):
        """He comes to another place."""
        cn_tarik.reset(self)
        self.passive = {}
        self.place, self.moved = None, NEVER  # where he was, and when he has moved last
        self.until = {}  # skill -> until when it holds
        self.again = {}  # skill -> not before
        self.healing = []  # [when, until when, share of his health, skill, seconds between two]
        self.armor, self.fades = 0, NEVER  # stacks of 1604, and when he loses the next one
        self.stacks = {}  # skill (1634, 1673) -> until when each of its stacks holds
        self.boost, self.chained = 0.0, False  # how much stronger the last signature ability is, and whether 1576 has a part in it
        self.row = None, 0  # the enemy that his weapon has hit last, and how often in a row
        self.hits, self.sharp = collections.Counter(), set()  # slot -> hits with this magazine; slots for which 1662 holds
        self.quick = set()  # slots for which 1661 holds
        self.low = False  # whether he is critically wounded
        self.rested = NEVER  # when 1621 has healed last
        self.ailing, self.nursed = {}, NEVER  # enemy -> until when it burns, is weak or slow because of him; when 1623 has healed last
        self.mended = NEVER  # when 1596 has
        self.nourished = NEVER  # when 1959 has given its last stack
        self.wards, self.warded = 0, NEVER  # stacks of 2264, and when it has given the last one
        self.raging, self.rages = NEVER, NEVER  # until when 1631 costs him health, and when it does so next
        self.covered = False  # whether an Overshield was there when he was hit last
        self.last = NEVER, False  # when a spread weapon of his has killed last, and whether 1683 has healed for that shot
        self.confined = {}  # enemy -> until when 1962 counts for it
        self.precise = None  # the enemy that his weapon has hit last, if it was a precision hit
        self.session.overshield.clear()

    def learn(self):
        """He is another character now, or wears something else. A skill that an artifact and a suit have counts once, with the higher level."""
        found, worn = collections.Counter(), self.session.artifacts.worn(self.session.characters.role)
        for levels in artifacts.skills(worn), artifacts.suits(worn):
            for skill, level in levels.items():
                found[int(skill)] = max(found[int(skill)], level)
        self.levels = +found
        for known in self.until, self.again:
            for skill in known.keys() - self.levels.keys():
                del known[skill]
        self.healing = [one for one in self.healing if one[3] in self.levels]
        if not self.levels.keys() & {1604, 1609}:
            self.armor = 0
        if 2264 not in self.levels:
            self.wards = 0
        if not self.levels.keys() & {1566, 1576, 1583}:
            self.boost = 0.0

    def number(self, skill, name):
        """One of its numbers at the level that he has; 0 if he does not have it, or if it does not count here."""
        level = self.levels.get(skill, 0) if self.usable else 0
        return abilities.number(f"@Artifact_Att_{skill}_{name}", level) if level else 0.0

    @property
    def usable(self):
        """In Bulwark Ops everybody is the same, as with the perks."""
        return not self.session.beginner and not self.session.bulwark.data

    # ---- how he is ----
    @property
    def state(self):
        if not self.session.landed:
            return AIRBORNE
        return MOVING if time.monotonic() - self.moved < STOPPED else STANDING

    def total(self, which):
        state = self.state
        return sum(self.number(skill, name) for skill, (when, name) in which.items() if when == state)

    def life(self):
        fight = self.session.combat
        return fight.life.get("hp", 0.0) / max(1.0, fight.full.get("hp", 1.0))

    @property
    def bare(self):
        """Whether his shield is broken."""
        return self.session.combat.life.get("shield", 0.0) <= 0

    def timed(self, skills):
        """What those of these skills add that hold now."""
        return sum(self.number(skill, "ratio") for skill in skills if self.until.get(skill, NEVER) > time.monotonic())

    def begin(self, skill, until):
        """One of RESIST holds from now on, or goes on. OURS: that only a new one counts as gained."""
        new = self.until.get(skill, NEVER) <= time.monotonic()
        self.until[skill] = until
        if new:
            self.resisting()

    def resisting(self):
        """He has got something that makes hits hurt less."""
        self.stack(1610, self.number(1610, "duration"))
        if 1609 in self.levels:
            self.fades = self.fades if self.armor else time.monotonic() + FADES
            self.armor = min(ARMORED, self.armor + round(self.number(1609, "buffLayer")))

    @property
    def resists(self):
        """How many of them he has now. Armored is one, however many stacks it has, and so is 1634."""
        now = time.monotonic()
        return sum(self.until.get(skill, NEVER) > now for skill in RESIST) + (self.armor > 0) + (self.many(1634) > 0) + (self.wards > 0)

    def mend(self, amount):
        """An ability of his gives him health. What these skills do for others whom he heals is not there."""
        if amount <= 0:
            return
        lost = 1 - self.life()
        spare = self.session.combat.heal(amount)
        if 1544 in self.levels:
            self.session.overshield.add(spare * self.number(1544, "ratio"), self.number(1544, "duration"))
        if 1568 in self.levels:
            self.session.overshield.share(int(lost / LOST + 1e-6) * self.number(1568, "ratio_2"), MENDED)
        if lost > 0 and self.life() >= 1:  # OURS: that his health must not have been full before
            if 1560 in self.levels:
                self.healing = [one for one in self.healing if one[3] != 1560]
                self.regrow(1560, "ratio", time.monotonic(), AFTER_FULL)
            if 1569 in self.levels:
                self.until[1569] = time.monotonic() + MENDED

    @property
    def sooner(self):
        """The share of the time that it takes until his health recovers."""
        return 1.0 if self.bare else 1 - self.number(1592, "ratio")

    def steady(self):
        """Whether a hit leaves his health coming back (1577)."""
        return random.random() < self.number(1577, "ratio")

    def many(self, skill):
        """How many stacks of a skill hold now."""
        now = time.monotonic()
        self.stacks[skill] = [until for until in self.stacks.get(skill, ()) if until > now]
        return len(self.stacks[skill])

    def stack(self, skill, seconds, most="buffLayer"):
        """One more. When he has all of them, it takes the place of the oldest."""
        if skill in self.levels:
            self.many(skill)
            most = max(1, round(self.number(skill, most)))
            self.stacks[skill] = [*self.stacks[skill], time.monotonic() + seconds][-most:]

    @property
    def lasting(self):
        """Whether he is being healed over time."""
        return bool(self.healing or self.session.traits.array or self.session.traits.song)

    @property
    def healing_received(self):
        """How much more or less every healing gives him."""
        more = self.number(1595, "ratio_1") + self.many(1959) * self.number(1959, "ratio")
        if 1520 in self.levels and self.life() > self.number(1520, "ratio_2"):
            more -= self.number(1520, "ratio_3")
        return more

    def matched(self):
        """Whether both of his weapons have the same element."""
        found = [combat.table("WeaponData").get(self.session.ammo[slot][1], {}).get("elementType") for slot in ("kinetic", "energy") if slot in self.session.ammo]
        return len(found) == 2 and found[0] in artifacts.ELEMENTS and found[0] == found[1]

    def full(self, health, shield):
        """How much health and shield he has with them."""
        self.counted = self.usable
        return (health * (1 + sum(sign * self.number(skill, HEALTH_NUMBER[skill]) for skill, sign in HEALTH.items())),
                shield * (1 + sum(sign * self.number(skill, SHIELD_NUMBER[skill]) for skill, sign in SHIELD.items())))

    def refit(self):
        """They begin to count, or no longer do: Bulwark Ops begins, or he has left it. He keeps the same share of his health and shield."""
        fight = self.session.combat
        shares = {name: fight.life[name] / max(1.0, most) for name, most in fight.full.items()}
        props = fight.grow()
        fight.life = {name: share * fight.full[name] for name, share in shares.items()}
        self.session.set_props(self.session.avatar_id, {**props, **fight.life})

    # ---- how hard hits are ----
    def always(self):
        """For everything that he does."""
        more = self.total(STRONGER) + self.timed(CAST_ALL)
        if self.bare:
            more += self.number(1601, "ratio_1")
        more += self.timed((1550, 1561, 2410)) + self.many(1631) * self.number(1631, "ratio_2") + self.many(1553) * self.number(1553, "ratio")
        if over := self.session.overshield.now:  # 1552: how it grows is ours, with the share that the Overshield is
            more += self.number(1547, "ratio_2")
            more += min(self.number(1552, "ratio_2"), self.number(1552, "ratio_1") * over / max(1.0, sum(self.session.combat.full.values())))
        if 1602 in self.levels:  # the note of its number: the share of the shield that becomes damage. OURS: measured by his health
            fight = self.session.combat
            more += min(self.number(1602, "ratio_2"), self.number(1602, "ratio_1") * fight.life.get("shield", 0.0) / max(1.0, fight.full.get("hp", 1.0)))
        more += self.timed((1569, 2265)) + (self.number(1570, "ratio") if self.lasting else 0.0)
        more += self.many(1610) * self.number(1610, "ratio") + self.timed((1605,))
        if self.session.traits.holds("barrier"):
            more += self.number(2266, "ratio")
        more += self.timed((1936, 2419))
        if 1934 in self.levels and self.session.traits.quick and self.session.traits.tough:
            more += self.number(1934, "ratio")
        if 1600 in self.levels:
            more += self.resists * self.number(1600, "ratio_1")
        if step := self.number(1618, "ratio_1"):  # for each part of his health that he has lost
            more += self.number(1618, "ratio_2") * int((1 - self.life()) / step + 1e-6)
        return more

    def gun(self, weak, blast, away, monster=None):
        """How much harder a hit with a weapon is. away: how far from him, in metres."""
        more, magazine = self.always() + self.timed((1687,)) + self.total(GUNS) + self.timed(CAST_GUNS), self.session.perks
        if blast and magazine.before > 1 and self.spread():  # the shot before has hit several at once
            more += self.number(1684, "ratio_1")
        if blast and magazine.shot and magazine.same[0] == monster:  # this shot has hit the enemy itself, too
            more += self.number(1685, "ratio_1")
        if away >= SNIPER and self.confined.get(monster, NEVER) > time.monotonic():  # OURS: the distance alone counts, with any weapon
            more += self.number(1962, "ratio_2" if away >= FARTHER else "ratio")
        if self.session.slot != "energy":
            more += self.timed((1541,))
        if 1608 in self.levels and not self.bare:
            more += self.number(1608, "ratio")
        if 1665 in self.levels and self.matched():
            more += self.number(1665, "ratio")
        if away >= SNIPER:
            more += self.number(1671, "ratio_2" if away >= FARTHER else "ratio_1")
        if blast:
            more += self.number(1943, "ratio_1")
        else:
            more += -self.number(1664, "ratio_1") if weak else self.number(1664, "ratio_2")
            if weak and self.state == STANDING:
                more += self.number(1674, "ratio")
        if self.session.slot in self.sharp:
            more += self.number(1662, "ratio")
        return max(0.0, 1 + more)

    def skill(self, place=None):
        """The same for an ability. place: Abilities.place."""
        more = self.always() + self.timed((1687,)) + self.total(SKILLS) + (self.number(1942, "ratio_2") if self.session.overshield.now else 0.0)
        if place in SIGNATURE:
            more += self.boost + self.many(1673) * self.number(1673, "ratio")
        return 1 + more

    def minion(self, monster):
        """How much harder a hit of one of his Summons is than one of his own."""
        more = self.number(1690, "ratio") + self.timed((1691,)) + (self.number(1692, "ratio") if self.row[0] == monster else 0.0)
        return (1 + more) * (1 - self.timed((1687,)) / self.skill())  # 1687 leaves them out

    def cushion(self, share):
        """How much of a hit gets through that would cost him this share of his health."""
        if 1675 in self.levels and share > self.number(1675, "ratio_1") and random.random() < self.number(1675, "ratio_2"):
            return 1 - self.number(1675, "ratio_3")
        return 1.0

    def dealt(self, monster, amount, weak, how, away, blast=False):
        """A hit of his weapon (how: its id) or of an ability (the number of the skill) has cost an enemy so much."""
        held = self.many(1634)
        self.stack(1634, WARDED)
        if self.many(1634) > held == 0:
            self.resisting()
        if blast and 1964 in self.levels and self.session.overshield.now:
            self.session.overshield.add(amount * self.number(1964, "ratio"), self.number(1964, "duration"))
        if blast and 1943 in self.levels:
            self.until[1943] = time.monotonic() + self.number(1943, "duration")
        if away <= CLOSE:
            self.stack(1673, self.number(1673, "duration"))
        if weak and 1965 in self.levels:
            self.begin(1965, time.monotonic() + self.number(1965, "duration"))
        if isinstance(how, int):
            if 1574 in self.levels and self.session.abilities.place(how) in SIGNATURE:
                self.session.combat.heal(amount * self.number(1574, "ratio"))
            return
        self.precise = monster if weak else None
        if weak and away <= PRECISE_NEAR and 1966 in self.levels:
            self.session.combat.heal(amount * self.number(1966, "ratio"))
        self.hits[self.session.slot] += 1
        self.row = monster, self.row[1] + 1 if self.row[0] == monster else 1
        if 1661 in self.levels and self.row[1] >= self.number(1661, "triggerCount"):
            self.quick.add(self.session.slot)
        if 1637 in self.levels and self.row[1] > self.number(1637, "triggerCount"):
            self.session.combat.heal(amount * self.number(1637, "ratio"))

    @property
    def guard(self):
        """How much of a hit gets through to him."""
        return self.through()

    def through(self, away=math.inf):
        """The same for a hit from so many metres away."""
        less = self.total(WEAKER) + self.number(1593, "ratio_2") + self.timed((1682,)) + self.armor * max(self.number(1604, "ratio"), self.number(1609, "ratio"))
        if self.bare:
            less += sum(self.number(skill, name) for skill, name in BROKEN.items())
        if away <= CLOSE:
            less += self.number(1622, "triggerCount") + self.timed((1965,))  # that is its name in the table
        if 1676 in self.levels:
            less += min(WARDS, self.session.traits.kit.scenery.summons) * self.number(1676, "ratio")
        if away > FAR and self.lasting and self.session.traits.favored("harm") > 0:
            less += self.number(1957, "ratio")
        less += self.timed((1554, 1963, 2408)) + (self.number(1547, "ratio_1") if self.session.overshield.now else 0.0)
        less += self.many(1634) * self.number(1634, "ratio") + (self.number(2264, "ratio") if self.wards else 0.0)
        if self.session.traits.holds("barrier") and math.dist(self.session.traits.walled, self.session.position) <= BARRIER:
            less += self.number(1613, "ratio")
        if 1520 in self.levels and self.life() > self.number(1520, "ratio_2"):
            less += self.number(1520, "ratio_1")
        return max(LEAST, 1 - less)

    def braced(self, element, away):
        """The same for the next hit of an element, after one that has begun it (1555: one of an element, 1558: any from near)."""
        now, less = time.monotonic(), 0.0
        for skill, begins, counts in (1555, element, element), (1558, away <= CLOSE, element and away <= CLOSE):
            if skill not in self.levels:
                continue
            if counts and self.until.get(skill, NEVER) > now:
                less, self.until[skill] = less + self.number(skill, "ratio"), NEVER
            elif begins and self.ready(skill, now):
                self.until[skill] = now + self.number(skill, "duration")
        return max(LEAST, 1 - less)

    # ---- what happens ----
    def afflict(self, enemy, seconds):
        """An ability of his has set an enemy on fire, or made it weak or slow."""
        now = time.monotonic()
        self.ailing[enemy] = max(self.ailing.get(enemy, NEVER), now + seconds)
        if 2265 in self.levels:  # once more makes it last longer
            self.until[2265] = min(now + self.number(2265, "duration_2"), max(now, self.until.get(2265, NEVER)) + self.number(2265, "duration_1"))

    def summoned(self):
        """Something of his own takes the field: a Clone, a drone, an Illusion."""
        self.heal(self.number(1679, "ratio"))
        self.hold(1687)

    def refilled(self):
        """An ability has brought bullets into a magazine."""
        self.hold(2419)

    def blinded(self, enemy):
        """An ability of his would blind an enemy, even if that is too strong for it."""
        if math.dist(self.session.places.get(enemy, (math.inf,) * 3), self.session.position) <= SNIPER:
            self.hold(1936)

    def confine(self, enemy):
        if 1962 in self.levels:
            self.confined[enemy] = time.monotonic() + self.number(1962, "duration")

    def hold(self, skill):
        """It counts from now on, for as long as its number says."""
        if skill in self.levels:
            self.until[skill] = time.monotonic() + self.number(skill, "duration")

    def spread(self):
        """Whether he has a spread weapon in his hands."""
        ammo = self.session.ammo.get(self.session.slot)
        return bool(ammo) and weaponry.role({"weaponID": ammo[1]}) == shields.ROLE[shields.SPREAD]

    def heal(self, share):
        self.session.combat.heal(share * self.session.combat.full["hp"])

    def cast(self, place, moves=False):
        """He uses an ability. place: Abilities.place. moves: whether it is a movement ability."""
        now = time.monotonic()
        after = self.timed((1566,)) if place in SIGNATURE else 0.0  # what a movement ability has left for this one
        if after:
            self.until[1566] = NEVER
        if moves:
            for skill in MOVEMENT:
                if skill in self.levels and (skill != 2410 or self.state == AIRBORNE):
                    (self.begin if skill in RESIST else self.until.__setitem__)(skill, now + self.number(skill, "duration"))
            self.heal(self.number(1619, "ratio"))
        for skill, (places, last) in CAST.items():
            if skill in self.levels and place in places and (skill != 1563 or self.state == STANDING):
                self.until[skill] = now + (last or self.number(skill, "duration"))
        if place in ABILITIES and 1631 in self.levels:
            self.raging, self.rages = now + self.number(1631, "duration"), max(self.rages, now)
        if place in ABILITIES and self.ready(1571, now):
            self.heal(self.number(1571, "ratio"))
        if place in SIGNATURE:  # what the last one has left for this one, and this one for the next
            chain = self.timed((1576,))
            self.boost, self.chained = chain + after + self.timed((1583,)), chain > 0
            if 1583 in self.levels:
                self.until[1583] = now + self.number(1583, "duration")
            if 1576 in self.levels:
                self.until[1576] = NEVER if self.chained else now + CHAIN
        if place in SIGNATURE:
            self.hold(1691)
        if place in SIGNATURE and 1572 in self.levels:
            mine = [one for one in self.healing if one[3] == 1572]
            if len(mine) >= STACKS:  # a new one takes the place of the oldest
                self.healing.remove(mine[0])
            self.regrow(1572, "ratio", now)

    def hands(self, now):
        """What the client has to know: {as in Attribute_attrSyncValueDict: how much}. How fast he goes, and how fast he reloads and shoots."""
        found, quarters = {}, 0
        if step := self.number(1594, "ratio_1") / 100:
            quarters = int((1 - self.life()) / step + 1e-6)
        faster = quarters * self.number(1594, "ratio_3")
        if self.until.get(1538, NEVER) > now:
            faster += self.number(1538, "ratio_2")
        if self.bare:
            faster += self.number(1601, "ratio_2")
        if self.until.get(1943, NEVER) > now:
            faster += self.number(1943, "ratio_2")
        if faster:
            found["incBaseSpeed@add@Artifact@entity"] = round(faster, 4)  # handling.py makes of it what the client reads
        for slot in list(self.session.ammo):
            if quarters:  # so much faster: the time is divided by it
                found[f"reloadTime@multi@Artifact@{slot}"] = round(1 / (1 + quarters * self.number(1594, "ratio_2")) - 1, 4)
            if slot in self.quick and 1661 in self.levels:
                found[f"incFireSpeed@add@Artifact@{slot}"] = self.number(1661, "ratio")
        return found

    def ready(self, skill, now, cd=None):
        """Whether he has a skill, and it is not too soon after the last time. If so, its time begins again."""
        if skill not in self.levels or now < self.again.get(skill, NEVER):
            return False
        self.again[skill] = now + (cd or self.number(skill, "cd"))
        return True

    def regrow(self, skill, name, now, pace=STEP):
        """Health comes back every second, or every few, for a while."""
        self.healing.append([now + pace, now + self.number(skill, "duration"), self.number(skill, name), skill, pace])

    def reloaded(self, slot="kinetic"):
        if 1662 in self.levels:
            (self.sharp.add if self.hits[slot] >= self.number(1662, "triggerCount") else self.sharp.discard)(slot)
        self.hits[slot] = 0
        self.quick.discard(slot)
        for skill in (1682, *(1541,) * (slot != "energy")):
            if skill in self.levels:
                (self.begin if skill in RESIST else self.until.__setitem__)(skill, time.monotonic() + self.number(skill, "duration"))

    def killed(self, enemy, how):
        """how: the id of the weapon, or the number of the skill; None: something else."""
        for skill, when in KILLS.items():
            if skill in self.levels and self.state == when:
                self.heal(self.number(skill, "ratio"))
        if 1683 in self.levels and isinstance(how, str) and weaponry.role({"weaponID": how}) == shields.ROLE[shields.SPREAD]:
            now, (before, healed) = time.monotonic(), self.last
            together = now - before < AT_ONCE
            if together and not healed:
                self.heal(self.number(1683, "ratio"))
            self.last = now, together
        ability = isinstance(how, int) and self.session.abilities.place(how) in ABILITIES
        source = combat.table("RoleData").get(self.session.characters.role, {}) if ability else combat.table("WeaponData").get(how, {})
        for skill, element in ELEMENTS.items():
            if skill in self.levels and source.get("elementType") == element and self.ready(skill, time.monotonic()):
                self.heal(self.number(skill, "ratio"))
        if ability:
            tier = combat.table("BasePrefab/MonsterPrefab").get(enemy.prefab_id, {}).get("numericTier", 1)
            if share := self.number(1573, "ratio_2" if tier >= weaponry.ELITE else "ratio_1"):
                self.heal(share)

        elif isinstance(how, str) and self.precise == enemy.eid and 1667 in self.levels:  # this number is no share
            self.session.overshield.add(self.number(1667, "ratio"), self.number(1667, "duration"))

    def shielded(self):
        """He has got an Overshield."""
        now = time.monotonic()
        for skill, seconds in GAINED.items():
            if skill in self.levels and (skill != 2408 or self.state == AIRBORNE):
                last = seconds or self.number(skill, "duration")
                if skill == 1963:  # each one adds to it
                    last = min(max(0.0, self.until.get(skill, NEVER) - now) + last, self.number(skill, "duration_2"))
                (self.begin if skill in RESIST else self.until.__setitem__)(skill, now + last)

    def broken(self):
        """His shield is broken."""
        now = time.monotonic()
        if self.ready(1546, now):
            self.session.overshield.share(self.number(1546, "ratio"), self.number(1546, "duration"))
        if self.ready(1530, now):  # after the hit, or that would take it away again
            self.session.later(0.0, self.session.step, self.patch)

    def patch(self):
        fight = self.session.combat
        if not fight.dead:
            fight.show(shield=min(fight.full["shield"], fight.life["shield"] + self.number(1530, "ratio") * fight.full["shield"]))

    def hurt(self, away=math.inf):
        """A hit from so many metres away has cost him something, and he is still alive."""
        now, life = time.monotonic(), self.life()
        self.wards = max(0, self.wards - 1)
        if 1538 in self.levels and random.random() < self.number(1538, "ratio_1"):
            self.until[1538] = now + self.number(1538, "duration")
        if self.covered:
            self.stack(1553, self.number(1553, "duration"), "layer")
        if 1604 in self.levels:
            self.fades = self.fades if self.armor else now + FADES
            self.armor = min(ARMORED, self.armor + 1)
        if away <= CLOSE and self.ready(1663, now, AGAIN):
            self.regrow(1663, "ratio", now)
        for skill in (1390, 1537):
            if skill in self.levels and life < self.number(skill, "ratio_1") and (skill != 1390 or away > CLOSE) and self.ready(skill, now):
                if skill == 1390:
                    self.heal(self.number(skill, "ratio_2"))
                else:
                    self.regrow(skill, "ratio_2", now)

    def died(self):
        cn_tarik.reset(self)
        self.until.clear()
        self.healing.clear()
        self.stacks.clear()
        self.sharp.clear()
        self.armor, self.boost, self.raging, self.wards = 0, 0.0, NEVER, 0

    def tick(self, now):
        """Ten times a second."""
        if self.session.characters.role == cn_tarik.ROLE:
            cn_tarik.tick(self, now)
        if self.usable != self.counted:
            self.refit()
        low = self.life() < CRITICAL
        if self.low and not low and 1605 in self.levels:
            self.until[1605] = now + self.number(1605, "duration")
        self.low = low
        position = self.session.position
        if self.place is None:
            self.place = tuple(position)
        elif math.dist(self.place, position) > STILL:
            self.place, self.moved = tuple(position), now
        if self.armor and now >= self.fades:
            self.armor, self.fades = self.armor - 1, self.fades + FADES
        if 2264 in self.levels:  # OURS: it is uninterrupted from the time when it would begin, also if his health is full
            if now - self.session.combat.hurt <= combat.HEALTH_AFTER * self.sooner:
                self.warded = now
            elif now - self.warded >= self.number(2264, "cd"):
                new, self.warded = not self.wards, now
                self.wards = min(round(self.number(2264, "buffLayer_2")), self.wards + round(self.number(2264, "buffLayer_1")))
                if new and self.wards:
                    self.resisting()
        if 1621 in self.levels and self.state == STANDING and now - self.rested >= STEP:
            self.rested = now
            self.heal(self.number(1621, "ratio"))
        if self.ailing:
            self.ailing = {enemy: until for enemy, until in self.ailing.items() if until > now and self.session.monsters.get(enemy, 0) > 0}
        if 1623 in self.levels and now - self.nursed >= STEP and any(
                enemy in self.session.places and math.dist(self.session.places[enemy], position) <= AILING for enemy in self.ailing):
            self.nursed = now
            self.heal(self.number(1623, "ratio"))
        if 1959 in self.levels and self.lasting and now - self.nourished >= self.number(1959, "duration_1"):
            self.nourished = now
            self.stack(1959, self.number(1959, "duration_2"))
            # one every 2 seconds for 6 seconds, up to 5: that only works if a new one makes the others last as long
            self.stacks[1959] = [now + self.number(1959, "duration_2")] * len(self.stacks[1959])
        if 1596 in self.levels and self.session.overshield.now and now - self.mended >= STEP:
            self.mended = now
            self.heal(self.number(1596, "ratio_1"))
        if 1614 in self.levels and self.usable and self.ready(1614, now):
            self.session.overshield.share(self.number(1614, "ratio"), self.number(1614, "duration"))
        if self.rages <= now < self.raging:
            self.rages, fight = now + RAGE, self.session.combat
            if self.life() > RAGE_NEEDS and not fight.dead:
                fight.show(hp=fight.life["hp"] - self.number(1631, "ratio_1") * fight.full["hp"])
                self.stacks[1631] = [*self.stacks.get(1631, ()), now + self.number(1631, "duration")][-RAGES:]
        for one in self.healing:
            if now >= one[0]:
                one[0] += one[4]
                self.heal(one[2])
        self.healing = [one for one in self.healing if one[0] <= one[1] + 0.01]
