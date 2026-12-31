"""The quests of Shifting Gates (docs/shifting_gates.md; in the client "TroveContract"). A beacon stands in the sector. Whoever starts it has to
shoot a few spheres, to find a chest or to hold a point, and gets Data for it.

The names in the level scripts say how they go on: on the right and on the left side of a sector there are four each, "右1" to "右4" and "左1" to
"左4", so one on each side at a time, in this order. The two golden ones of a sector have no number."""
import functools
import json
import math
import os
import random
import re
import time

import combat
import missions
import strikes

LEVEL = {"A": "S2_Trove_area_3", "B": "S2_Trove_area_1", "C": "S2_Trove_area_2"}  # sector -> its level script
NAME = re.compile(r"^(?:(?P<side>[右左])(?P<turn>\d))?.*?(?P<gold>金?)色?(?P<kind>打?球|宝箱|占点)"
                  r"-?(?P<gold2>金?)(?P<number>\d*)[-（(]*(?P<what>.*)$")
KINDS = {"球": "spheres", "打球": "spheres", "宝箱": "chest", "占点": "point"}
START, OPEN = 1016, 61  # InteractData: that of a quest ("Trove合约"), and of a chest
DONE = "ts01122"  # MessageData: "Quest complete. Data rewards dropped!"
BEACON, SCAN, OPENING = "e31311", "e31312", "e31319"  # effects: it stands there, twice, and somebody has started it
AGAIN, GOLDEN = 15.0, 240.0  # seconds until the next one on the same side, and before the first golden one; ours
HOLD, RADIUS = 100 / 15, 5.5  # seconds to hold a point alone (CProgress_rate 15 in a recording), and how near one has to be (effectRadius)
GUARDS = 0.1, 3  # the level script calls the group at a point "10%干扰怪"; how many there are is ours
OCCUPYING, NOBODY, FINISHED = 1, 0, 4  # UConst.OccupyStatus
READY, BROKEN = 0, 3  # Status_state of a sphere
NOTHING, APPEARED = "s3127", 2  # a model without anything to see: the look of a sphere is an effect; BornStatus_bornState of a chest
STAYS = 4.0  # seconds that an open chest and what is left of a sphere stay there
SPHERE = ("shapeType", "shapeArgs", "scaleVec3", "configureRBData", "customDestroyEffect", "destroyWhenBroken", "ignoredByMonster", "canBeExplode")
POINT = ("charid", "effectRadius", "imgIcon", "needOpenUI", "prgStyle", "shapeLayer")


@functools.lru_cache(None)
def script(sector):
    """{key: thing}"""
    try:
        with open(os.path.join(missions.LEVELS, LEVEL[sector] + ".json"), encoding="utf-8") as f:
            return {key: {**thing, "script": LEVEL[sector]} for key, thing in json.load(f)["Entities"].items()}
    except OSError:
        return {}


@functools.lru_cache(None)
def quests(sector):
    """{side: [quest, in their order]}, the golden ones under "金". A quest: {"kind", "start", "icon", "effects", "drops", "parts", "guards"},
    with the keys of its things; drops: how much Data lies where.
    Things belong together that have the same kind and number, except for the icon and the effects, whose names have slips: they are those at
    the same spot."""
    things, found, order = script(sector), {}, {}
    for key, thing in things.items():
        name = NAME.match(thing["Edit"].get("editName") or "")
        if name:
            gold = bool(name["gold"] or name["gold2"] or "金" in name["what"][:2])
            one = found.setdefault((name["kind"][-1], gold, "" if gold else name["number"]), [])
            if thing["Type"] == "EmptyEntity":
                order[name["side"] or "金", int(name["turn"] or 0), name["kind"][-1]] = one, KINDS[name["kind"]]
            else:
                one.append(key)
    sides = {}
    for (side, _, _), (keys, kind) in sorted(order.items(), key=lambda entry: entry[0]):
        by = {}
        for key in keys:
            by.setdefault(things[key]["Type"], []).append(key)
        if "InteractEntity" in by:
            start = missions.place(things[by["InteractEntity"][0]])
            near = {thing["Property"].get("sceneEffectIDStr", "icon"): key for key, thing in things.items()
                    if thing["Type"] in ("SceneEffect", "TroveGuidePointEntity") and math.dist(missions.place(thing), start) < 3.0}
            drops = {key: int(worth[1]) for key in by.get("ItemDropEntity", ())
                     if (worth := re.search(r"掉落块(?:\d-)?(\d+)$", things[key]["Edit"]["editName"]))}
            sides.setdefault(side, []).append({
                "kind": kind, "golden": side == "金", "start": by["InteractEntity"][0], "icon": near.pop("icon"), "effects": near, "drops": drops,
                "parts": by.get({"spheres": "Destructible", "chest": "TreasureBoxBase", "point": "OccupyPointPVE"}[kind], []),
                "guards": by.get("BatchSpawn", [])})
    return sides


def empty(known):
    """The properties of a point that nobody has. known: those of the level script."""
    return {"statusCode": NOBODY, "entityIDList": [], "CProgress_point": 0.0, "CProgress_minPoint": 0.0, "CProgress_maxPoint": 100.0,
            "CProgress_rate": 0.0, **{name: known[name] for name in POINT if known.get(name) not in (None, "")}}


class Point:
    """A point that the player has to hold for a while (OccupyPointPVE). What he has does not get less when he leaves."""
    def __init__(self, trove, eid, spot, seconds, crew=None):
        """crew: that of a mission. Then it is enough if one of them is there (crew.Crew)."""
        self.crew, self.listed = crew, []  # listed: who the client knows as those that hold it
        self.trove, self.session, self.eid, self.spot, self.seconds = trove, trove.session, eid, spot, seconds
        self.held, self.since = 0.0, None  # seconds before; when he has come

    def screens(self):
        """[(session, entity)]: whose clients show it."""
        return [(self.session, self.eid)]

    def say(self, props):
        for session, eid in self.screens():
            session.set_props(eid, props)

    def change(self, what, value):
        for session, eid in self.screens():
            getattr(session, what)(eid, "entityIDList", value)

    def tick(self, now):
        """Whether he has it now."""
        if self.crew:
            those = [one for one in self.crew.standing() if one.position and math.dist(one.position, self.spot) < RADIUS]
        else:
            those = [self.session] if not self.session.combat.dead and self.trove.near(self.spot, RADIUS) else []
        inside = bool(those)
        full = self.since is not None and self.held + now - self.since >= self.seconds
        if self.since is not None and (full or not inside):
            self.held, self.since = self.held + now - self.since, None
            self.among([])
            self.say({"statusCode": FINISHED if full else NOBODY, "CProgress_rate": 0.0,
                      "CProgress_point": min(100.0, 100.0 * self.held / self.seconds)})
        elif inside and self.since is None:
            self.since = now
            # In this order: the client shows how far he is when the status says that he is among those
            self.among(those)
            for props in ({"CProgress_refreshTime": time.time(), "CProgress_point": 100.0 * self.held / self.seconds},
                          {"CProgress_rate": 100.0 / self.seconds}, {"statusCode": OCCUPYING}):
                self.say(props)
        elif inside and those != self.listed:
            self.among(those)
        return full

    def done(self, now):
        """How many seconds of it are done."""
        return self.held + (now - self.since if self.since is not None else 0.0)

    def end(self):
        """Somebody has it, maybe a player whose own clock was a moment ahead."""
        self.held, self.since = self.seconds, None
        self.among([])
        self.say({"statusCode": FINISHED, "CProgress_rate": 0.0, "CProgress_point": 100.0})

    def among(self, those):
        for one in self.listed:
            if one not in those:
                self.change("list_pop", self.listed.index(one))
                self.listed = [other for other in self.listed if other is not one]
        for one in those:
            if one not in self.listed:
                self.change("list_append", one.avatar_id.decode())
                self.listed = [*self.listed, one]


class Crowd:
    """Those in the sector who can hold a point together. As long as rivals stand in it, too, nobody holds it; that is ours."""
    def __init__(self, trove, spot):
        self.trove, self.spot, self.last = trove, spot, []  # last: who held it, the last time that somebody did

    def standing(self):
        match, sector = self.trove.match, self.trove.sector
        bots = [bot for bot in match.squad.here if bot.trove.sector == sector and not bot.others.pvp.over]
        those = [one for one in (*match.inside(sector), *bots)
                 if one.position and not one.combat.dead and math.dist(one.position, self.spot) < RADIUS]
        if len({one.trove.camp for one in those}) > 1:
            return []
        self.last = those or self.last
        return those


class Deed:
    """How far a quest is, for all players of the match (rivals.Match.deeds)."""
    def __init__(self, plan):
        self.plan, self.drops, self.begun = plan, dict(plan["drops"]), False
        self.left = {*plan["parts"]}  # keys of what has to be done
        self.started_by = None  # camp that activated the beacon
        self.held = {}  # key of a point -> how many seconds of it are done
        self.by, self.over = None, None  # who has done the last part, and when


class Quests:
    """Those that one player sees. trove: his match (trove.Trove). What has been done is the same for everybody (Deed)."""
    def __init__(self, trove):
        self.trove, self.session = trove, trove.session
        self.now = {}  # side -> what is there: a Quest

    def clear(self):
        """He leaves the sector."""
        for one in self.now.values():
            one.remove()
        self.now = {}

    def tick(self, now):
        sector, match = self.trove.sector, self.trove.match
        for side, those in quests(sector).items():
            place, one = (sector, side), self.now.get(side)
            if one:
                one.tick(now)
            deed = match.deeds.get(place)
            if deed and deed.over is not None and now > deed.over + STAYS:
                del match.deeds[place]
                match.turns[place] = match.turns.get(place, 0) + 1
                match.later[place] = now + (GOLDEN if side == "金" else AGAIN)
            elif not deed and now >= match.later.get(place, 0.0) and (side != "金" or time.time() > self.trove.ends - GOLDEN):
                match.deeds[place] = Deed(those[match.turns.get(place, 0) % len(those)])
            deed = match.deeds.get(place)
            if one and one.deed is not deed:
                one.remove()
                del self.now[side]
            if deed and side not in self.now and deed.over is None:
                self.now[side] = Quest(self.trove, sector, deed.plan, deed)

    @property
    def busy(self):
        """Whether one has begun that is not done yet."""
        return any(one.begun and one.parts for one in self.now.values())

    def use(self, eid):
        for one in self.now.values():
            one.use(eid)

    def hit(self, eid):
        """Whether the player has hit a sphere."""
        return any(one.hit(eid) for one in self.now.values())


class Quest:
    """One of them, as this player sees it."""
    def __init__(self, trove, sector, plan, deed=None):
        self.trove, self.session, self.things, self.plan = trove, trove.session, script(sector), plan
        self.deed = deed or Deed(plan)
        self.there = []  # entities
        self.parts = {}  # entity -> key: what is left to do
        self.points = {}  # entity -> Point
        self.beacon, self.begun, self.told = [], False, False
        if self.deed.begun:  # by somebody else, before he came
            self.show()
            return
        trove.mark(icons().get(plan["icon"]), True)
        self.beacon = [self.make(plan["start"], **strikes.usable(START, 0, None)), self.make(plan["icon"])]
        self.beacon += [self.make(plan["effects"][effect]) for effect in (BEACON, SCAN) if effect in plan["effects"]]

    def make(self, key, **props):
        eid = self.session.create_in_space(self.things[key]["Type"], {**missions.ids(self.things, key), **props}, missions.place(self.things[key]))
        self.there.append(eid)
        return eid

    def gone(self, eid):
        if eid in self.there:
            self.there.remove(eid)
            self.session.remove_entity(eid)

    def remove(self):
        self.trove.mark(icons().get(self.plan["icon"]), False)
        for eid in [*self.there]:
            self.gone(eid)

    def use(self, eid):
        if not self.begun and self.beacon and eid == self.beacon[0]:
            self.begin()
        elif self.plan["kind"] == "chest" and self.parts.get(eid) in self.deed.left and self.trove.near(self.spot(self.parts[eid]), 6.0):
            self.finish(eid)

    def begin(self):
        """He has started it, if nobody else was faster."""
        first, self.deed.begun = not self.deed.begun, True
        if first:
            self.deed.started_by = self.trove.camp
        self.show()
        if first and self.plan["guards"] and random.random() < GUARDS[0]:
            self.trove.guard(self.spot(self.plan["guards"][0]), GUARDS[1])

    def show(self):
        """It has begun: what there is to do."""
        self.begun = True
        self.trove.mark(icons().get(self.plan["icon"]), False)
        for eid in self.beacon:
            self.gone(eid)
        if OPENING in self.plan["effects"]:
            self.make(self.plan["effects"][OPENING])
        for key in self.plan["parts"]:
            if key not in self.deed.left:
                continue
            known = self.things[key]["Property"]
            if self.plan["kind"] == "spheres":
                props = {"Status_state": READY, "charid": NOTHING, "maxhp": 100.0, "hp": 100.0, "camp": 3,
                         **{name: known[name] for name in SPHERE if name in known}}
            elif self.plan["kind"] == "chest":
                props = {"Status_state": strikes.CLOSED, "BornStatus_bornState": APPEARED, "charid": known["charid"], **strikes.usable(OPEN, 0, None)}
            else:
                props = empty(known)
            eid = self.make(key, **props)
            self.parts[eid] = key
            if self.plan["kind"] == "point":
                shared = self.trove.shared or (self.trove.match and self.trove.match.squad.here)
                self.points[eid] = Point(self.trove, eid, self.spot(key), HOLD, Crowd(self.trove, self.spot(key)) if shared else None)
                self.points[eid].held = self.deed.held.get(key, 0.0)

    def spot(self, key):
        return tuple(missions.place(self.things[key]))

    def hit(self, eid):
        if self.plan["kind"] != "spheres" or eid not in self.parts:
            return False
        if self.parts[eid] in self.deed.left:
            self.finish(eid)
        return True

    def finish(self, eid, who=None):
        """He, or somebody else, has done one part. Data lies there when it was the last one; at the two points of a golden one at each."""
        deed, key, who = self.deed, self.parts[eid], who or self.session
        deed.left.discard(key)
        spots = sorted(deed.drops, key=lambda drop: math.dist(self.spot(drop), self.spot(key)))
        for drop in spots if not deed.left else spots[:1] if len(spots) > 1 else ():
            self.trove.drop(deed.drops.pop(drop) * (2 if self.trove.double else 1), self.spot(drop))
        if not deed.left:
            deed.by, deed.over = who, time.monotonic()
            if self.plan.get("golden"):
                if getattr(who, "bot", False):
                    if not who.combat.dead:
                        who.combat.show(shield=who.combat.full["shield"])
                else:
                    who.research.shield(1.0)  # our stand-in for the extra shield, as for cards
        self.look()

    def look(self):
        """What has been done, by him or by others, happens on his screen."""
        deed = self.deed
        if deed.begun and not self.begun:
            self.show()
        for eid in [eid for eid, key in self.parts.items() if key not in deed.left]:
            del self.parts[eid]
            if eid in self.points:
                self.points.pop(eid).end()
            else:
                self.session.set_props(eid, {"hp": 0.0, "Status_state": BROKEN} if self.plan["kind"] == "spheres" else {"Status_state": strikes.OPENED})
        if deed.over is not None and not self.told:
            self.told = True
            if deed.by is self.session or self.trove.match.camps.get(deed.by) == self.trove.camp:  # his fireteam; that is ours
                self.session.entity_call("ShowTipsByMessageID", DONE, eid=self.session.avatar_id)

    def tick(self, now):
        self.look()
        for eid, point in [*self.points.items()]:
            full, key = point.tick(now), self.parts[eid]
            self.deed.held[key] = max(self.deed.held.get(key, 0.0), point.done(now))
            if full:  # each client's session counts for itself, also that of somebody who only looks on
                self.finish(eid, next(iter(point.crew.last), None) if point.crew else None)


@functools.lru_cache(None)
def icons():
    """{key of a point of the level scripts: key of its icon}"""
    return {icon["onlyKey"].rsplit("_", 1)[-1]: key for key, icon in combat.table("Ets2Data/TroveMapIconData").items() if icon.get("contractType")}
