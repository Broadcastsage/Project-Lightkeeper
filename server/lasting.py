"""What goes on hurting a player whom another one has hit (docs/pvp.md, "Lasting damage"): Wolf's flames, Finnala's Scorched, Helhest's Arc residue,
and the barriers that hurt whoever touches them.

It hangs on the one who suffers from it, so it ends with him: when he falls, leaves the match or the place, or is on the same side as the other one.
Every number is the one against players (PVPVal in SkillLiteParamData); BuffInfo says how it looks."""
import collections
import math
import time

import abilities
import combat

# skill: whose kill it is; cost, every, lasts, most: names in SkillLiteParamData, or numbers; buff: BuffInfo
Kind = collections.namedtuple("Kind", "skill cost every lasts most buff")
FLAMES = Kind(1792, "308_a2_05", 1.0, "308_a2_04", 1, 1002)
SCORCHED = Kind(2133, "207_b1_01", "207_b1_02", "207_b1_03", "207_b1_04", 1988)  # OURS: which one of her five alike buffs it is
RESIDUE = Kind(2805, "309_a2_10", 1.0, "309_a2_07", "309_a2_11", 2183)
KABR, MARU, FINNALA, RESOLUTE, HELHEST = "h202", "h206", "h207", "h211", "h309"
SLASH = 2147  # Finnala's second ability: what Scorched would still have cost comes at once
SALVO, BOOST = 2805, 1055  # Helhest: the rockets, and the drone that leaves the residue
BARRIERS = {KABR: ("202_a1_04", "202_a1_05"), RESOLUTE: ("211_a1_04", "211_a1_05"), MARU: ("206_a1_05", 0.5)}  # what a touch costs, and how often
TOUCH = 2.0  # OURS, as for enemies (kits.RIFT): how near somebody is who touches a barrier
WALL_EVERY, WALL_STACKS = 2.0, 2  # OURS, as for enemies: Finnala's


def number(name):
    """The one against players."""
    return combat.table("SkillLiteParamData").get(name, {}).get("PVPVal", 0.0) if isinstance(name, str) else name


class Ailments:
    """All of it on one player, or on a bot."""
    def __init__(self, whom):
        self.whom = whom
        self.on = {}  # (entity id of who did it, kind) -> [who did it, stacks, until when, when it hurts next]
        self.told = {}  # kind -> {entity id: (session whose client shows it, (stacks, until when))}

    def add(self, by, kind, stacks=1, seconds=None):
        """More of it, and all of it lasts from now on. OURS: that of two players does not become one."""
        if self.whom.combat.dead or stacks <= 0:
            return
        now, key = time.monotonic(), (by.avatar_id, kind)
        one = self.on.setdefault(key, [by, 0, 0.0, now + number(kind.every)])
        one[1:3] = min(int(number(kind.most)), one[1] + int(stacks)), now + (number(kind.lasts) if seconds is None else seconds)
        self.show(kind)

    def spend(self, by, kind):
        """It is over. Returns what it would still have cost."""
        _, stacks, until, again = self.on.pop((by.avatar_id, kind), (None, 0, 0.0, 0.0))
        self.show(kind)
        return stacks * number(kind.cost) * max(0, math.floor((until - again) / number(kind.every) + 1e-6) + 1)

    def tick(self, now):
        """Ten times a second."""
        for key, one in list(self.on.items()):
            if self.on.get(key) is not one:  # he has died of another one
                continue
            by, kind = one[0], key[1]
            if self.whom.combat.dead or self.whom.others.pvp.over or by.others.pvp.rival(self.whom.avatar_id) is not self.whom:
                del self.on[key]
            while self.on.get(key) is one and one[3] <= min(now, one[2]):
                one[3] += number(kind.every)
                by.others.pvp.wears(self.whom, one[1] * number(kind.cost), kind.skill)
                if self.whom.combat.dead:
                    self.clear()
            if self.on.get(key) is one and now >= one[2]:
                del self.on[key]
            if key not in self.on:
                self.show(kind)

    def clear(self):
        kinds = {kind for _, kind in self.on}
        self.on = {}
        for kind in kinds:
            self.show(kind)

    def show(self, kind):
        """His client has the picture and the fire on him, and so have those who see him."""
        mine = [one for (_, what), one in self.on.items() if what is kind]
        count, until = max((one[1] for one in mine), default=0), max((one[2] for one in mine), default=0.0)
        told, eid = self.told.setdefault(kind, {}), self.whom.avatar_id
        for viewer in self.viewers():
            if eid not in viewer.guids:
                continue
            seen, before = told.get(viewer.avatar_id, (None, None))
            before = before if seen is viewer else None
            if count and before != (count, until):
                now = time.time()
                ends = now + until - time.monotonic()
                if before:  # a whole new entry for a buff that is there changes nothing on the screen
                    viewer.set_attr(eid, ["BuffLite_syncBuffData", kind.buff, "stackNum"], count)
                    for name, value in ("startTime", now), ("duration", ends - now), ("endTime", ends):
                        viewer.set_attr(eid, ["BuffLite_detailBuffData", kind.buff, name], value)
                    told[viewer.avatar_id] = viewer, (count, until)
                    continue
                viewer.set_attr(eid, ["BuffLite_syncBuffData", kind.buff], {
                    "cid": kind.buff, "buffID": kind.buff, "buffLevel": 1, "stackNum": count, "casterID": mine[0][0].avatar_id.decode()})
                viewer.set_attr(eid, ["BuffLite_detailBuffData", kind.buff], {
                    "cid": kind.buff, "maxStackNum": int(number(kind.most)), "startTime": now, "endTime": ends, "duration": ends - now,
                    "effectInterval": float(number(kind.every)), "targetID": eid.decode()})
                told[viewer.avatar_id] = viewer, (count, until)
            elif not count and before:  # the client reports an error when it has to take away what it does not have
                viewer.set_attr(eid, ["BuffLite_syncBuffData", kind.buff], None)
                viewer.set_attr(eid, ["BuffLite_detailBuffData", kind.buff], None)
        if not count:
            told.clear()

    def viewers(self):
        """A bot has no client himself."""
        whom = self.whom
        return whom.seen_by() if hasattr(whom, "seen_by") else [whom, *whom.others.shows()]


def struck(me, who, spell, skill):
    """An ability has cost another player something. What of it goes on?"""
    ails, role = who.others.pvp.ails, me.characters.role
    if spell in abilities.BURNS:
        seconds = number(FLAMES.lasts)
        ails.add(me, FLAMES, seconds=seconds if me.others.pvp.fair else me.talents.burning(spell, seconds))
    elif role == FINNALA and skill == SLASH:
        if rest := ails.spend(me, SCORCHED):
            me.others.pvp.wears(who, rest, SCORCHED.skill)
    elif role == FINNALA and me.abilities.place(skill) == "superAbility":
        ails.add(me, SCORCHED, number("207_s1_07"))
    elif role == HELHEST and skill == SALVO and me.traits.kit.drone(BOOST):
        ails.add(me, RESIDUE)


class Touch:
    """The barriers of one player: who of the others stands at them."""
    def __init__(self, session):
        self.session, self.again = session, {}  # entity id -> when it hurts him again

    def spots(self):
        """Where they are, and how near one has to be."""
        role, kit = self.session.characters.role, self.session.traits.kit
        if role == MARU:  # she holds it in front of her
            return ([kit.before(1.5)] if kit.engulfs > time.monotonic() else []), TOUCH
        if role == FINNALA or role in BARRIERS:
            return [wall[0] for wall in kit.walls if wall[1] > time.monotonic()], number("207_a1_04") + 0.5 if role == FINNALA else TOUCH
        return [], 0.0

    def tick(self, now):
        me = self.session
        spots, reach = self.spots() if not me.combat.dead and me.arrived and me.position else ([], 0.0)
        if not spots:
            self.again.clear()
            return
        role = me.characters.role
        for eid in list(me.others.shown):
            who = me.others.pvp.rival(eid)
            if (not who or not who.arrived or not who.position or who.combat.dead or who.others.pvp.over or now < self.again.get(eid, 0.0)
                    or min(math.dist(spot, who.position) for spot in spots) > reach):
                continue
            if role == FINNALA:
                self.again[eid] = now + WALL_EVERY
                who.others.pvp.ails.add(me, SCORCHED, WALL_STACKS)
            else:
                cost, every = BARRIERS[role]
                self.again[eid] = now + number(every)
                me.others.pvp.wears(who, number(cost), me.traits.kit.ENGULF if role == MARU else me.traits.kit.BARRIER)
