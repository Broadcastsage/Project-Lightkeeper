"""Iron Medley (docs/pvp.md): the matches of Iron Bar with rules of their own, one of them each day. The rules in words are in the patch notes of 27 November
2025: https://www.playdestinyrising.com/patches/20251127/41119_1273481.html

The Clone Warriors: everybody is the same character, that of the day. Momentum: capturing a zone and defeating
others fill it, and then there is an overshield and the abilities come back faster.

Tag-Team Rumble: everybody is on his own, and somebody else after each death, by chance. From the middle of the match on the first one is wanted: he has an
overshield and is faster, and who defeats him gets more points. Sparks of Light give a point, heavy ammunition and energy for the abilities.

From the client: which characters it was on which day (ScheduleMultipleData 401005 and 401006), the bar of the Momentum, which shows two buffs of the
player (PVPStrengthUI), the buff of who is wanted, and the Sparks: zones with the name SPARK (OccupyPointPVP._PlayOccupyEffect) in the level script."""
import datetime
import functools
import math
import random
import time

import characters
import combat
import contracts
import missions
import pvp

CLONES, TAG = "PvpCloneOccupyDataEntity", "PvpRumbleDataEntity"  # DungeonData.dataEntity
ARSENAL = "PvpDeathMatchDataEntity"
KINDS = CLONES, TAG, ARSENAL
SCHEDULE, CROWD = 401005, 401006  # ScheduleMultipleData: `extra` has the character, or {map: the characters}
KILL, CAPTURE = 0.34, 0.5  # how much of the Momentum they are. Ours
BAR, MOMENTUM, FULL = 2600, 2766, 100  # PVPStrengthUI: STRENGTH_BUFF_COUTER, STRENGTH_BUFF, STRENGTH_COUNT_FULL
LASTS, SHIELD, FASTER = 10.0, 0.3, 0.05  # seconds, the overshield as a share of health and shield, and the energy of the abilities each second. Ours


WANTED = 2944  # BuffInfo: its picture is buff_pvp_wanted
BOUNTY, PACE = 2, 0.15  # points more for who defeats him, and how much faster he is. Ours
CHANGES = 1.0  # seconds after his death when somebody is another character. Ours
SPARK, SPARKS = "s3127", "SPARK"  # charid and name of a Spark of Light
AT_ONCE, AGAIN, NEAR = 2, 15.0, 2.5  # so many are there, seconds until the next one, and metres to it. Ours
WORTH, ENERGY = 1, 0.5  # its points, and the energy of the abilities. Ours


def kind(place):
    return combat.table("DungeonData").get(str(place), {}).get("dataEntity")


def film(place):
    """Seconds of the film at the beginning, and a little more for the way there and back."""
    name = combat.table("DungeonData").get(str(place), {}).get("startMovieData", {}).get("id")
    return combat.table("TimelineMovieData").get(str(name), {}).get("movieTime", 0.0) + 1.5


@functools.lru_cache(None)
def heroes():
    """The characters in the order of their days, as this server names them: pvp308 is h308."""
    rows = sorted(combat.table("ScheduleMultipleData").get(str(SCHEDULE), {}).values(), key=lambda row: row["startTime"])
    names = ["h" + row["extra"][0][3:] for row in rows if row.get("extra")]
    return [name for name in names if name in characters.everybody()]


@functools.lru_cache(None)
def crowds(place):
    """The characters of this map in Tag-Team Rumble, day after day."""
    rows = sorted(combat.table("ScheduleMultipleData").get(str(CROWD), {}).values(), key=lambda row: row["startTime"])
    days = [["h" + name[3:] for name in (row.get("extra") or {}).get(str(place), [])] for row in rows]
    return [found for names in days if (found := [name for name in names if name in characters.everybody()])]


def anybody(place, but=None, day=None):
    """One of those of today, by chance, but not the one he is."""
    days = crowds(place)
    those = [name for name in days[(day or datetime.date.today()).toordinal() % len(days)] if name != but] if days else []
    return random.choice(those) if those else None


def bound(place):
    """Whether nobody can choose who he is on this map."""
    return kind(place) == ARSENAL or kind(place) == CLONES and bool(heroes()) or kind(place) == TAG and bool(crowds(place))


def hero(place, day=None):
    """Who somebody is on this map when he comes, or None. The event is over, so its days go round and round (ours)."""
    if kind(place) == TAG:
        return anybody(place, day=day)
    if kind(place) != CLONES or not heroes():
        return None
    return heroes()[(day or datetime.date.today()).toordinal() % len(heroes())]


class Rules:
    """What a mode has more than Control or Rumble, for all players of a match."""
    buffs = ()

    def __init__(self):
        self.shown = {}  # one -> {buff: how many the client has}

    def begin(self):
        """The match begins."""

    def joined(self, one):
        """He has come after the beginning."""

    def captured(self, one):
        """He was in a zone that his team has got."""

    def killed(self, who, by):
        """Returns the points that it is worth more."""
        return 0

    def clear(self, one):
        """He has nothing of it any more."""
        for buff in self.buffs:
            self.show(one, buff, 0)

    def died(self, one):
        """He is dead: this comes again and again until he is back."""
        self.clear(one)

    def left(self, those):
        """Only those still play."""
        for one in [one for one in self.shown if one not in those]:
            self.clear(one)
            self.shown.pop(one, None)

    def show(self, one, buff, count, seconds=-1.0):
        """The client has the buff so many times. 0: not any more."""
        shown, me = self.shown.setdefault(one, {}), one.avatar_id
        if count and shown.get(buff):
            one.set_attr(me, ["BuffLite_syncBuffData", buff, "stackNum"], count)
        elif count:
            now = time.time()
            one.set_attr(me, ["BuffLite_syncBuffData", buff], {"cid": buff, "buffID": buff, "buffLevel": 1, "stackNum": count, "casterID": me.decode()})
            one.set_attr(me, ["BuffLite_detailBuffData", buff], {
                "cid": buff, "maxStackNum": FULL, "startTime": now, "endTime": now + seconds if seconds > 0 else -1.0, "duration": seconds,
                "effectInterval": 1.0, "targetID": me.decode()})
        elif shown.get(buff):  # it reports an error when it has to take away what is not there
            for name in "syncBuffData", "detailBuffData":
                one.set_attr(me, ["BuffLite_" + name, buff], None)
        shown[buff] = count


class Momentum(Rules):
    """The Clone Warriors."""
    buffs = BAR, MOMENTUM

    def __init__(self):
        super().__init__()
        self.full, self.until, self.next = {}, {}, {}  # one -> how full, 0 to 1; until when he is in it; when his abilities get the next bit

    def add(self, one, share):
        now = time.monotonic()
        if one.combat.dead or self.until.get(one, 0.0) > now:
            return
        self.full[one] = self.full.get(one, 0.0) + share
        if self.full[one] >= 1:
            self.full[one], self.until[one], self.next[one] = 0.0, now + LASTS, now + 1
            one.overshield.share(SHIELD, LASTS)
            self.show(one, MOMENTUM, 1, LASTS)
        self.show(one, BAR, round(FULL * self.full[one]))

    def captured(self, one):
        self.add(one, CAPTURE)

    def killed(self, who, by):
        self.add(by, KILL)
        return 0

    def clear(self, one):
        for each in self.full, self.until, self.next:
            each.pop(one, None)
        super().clear(one)

    def tick(self, now):
        for one, until in list(self.until.items()):
            if now >= until:
                self.clear(one)
            elif now >= self.next[one]:
                self.next[one] = now + 1
                one.abilities.faster(FASTER)


class Hunt(Rules):
    """Tag-Team Rumble. match: ironbar.Match."""
    buffs = WANTED,

    def __init__(self, match):
        super().__init__()
        self.match, self.wanted, self.half = match, None, math.inf  # half: from then on somebody is wanted
        self.dead = {}  # one -> when he becomes somebody else, or None if he is that already
        self.sparks, self.next = {}, []  # entity id -> (key, position); when the next ones come

    @functools.cached_property
    def places(self):
        """{key: (level script thing, position)} of the Sparks."""
        return {key: (thing, missions.place(thing)) for key, thing in missions.script(self.match.place).items()
                if thing["Property"].get("charid") == SPARK and missions.place(thing)}

    def begin(self):
        now = time.monotonic()
        self.half, self.next = now + self.match.seconds / 2, [now] * min(AT_ONCE, len(self.places))

    def killed(self, who, by):
        return BOUNTY if who is self.wanted else 0

    def clear(self, one):
        if one is self.wanted:
            self.wanted = None
            one.traits.favors.pop("wanted", None)
            one.overshield.clear()
        super().clear(one)

    def died(self, one):
        self.clear(one)
        now = time.monotonic()
        at = self.dead.setdefault(one, now + CHANGES)
        if at is not None and now >= at:
            self.dead[one] = None
            if name := anybody(self.match.place, one.characters.role):
                one.characters.lend(name)

    def tick(self, now):
        for one in [one for one in self.dead if not one.combat.dead]:
            del self.dead[one]
        if now >= self.half:
            self.hunt()
        self.light(now)

    def hunt(self):
        """The first one is wanted, if there is only one and he is alive. Another one who gets ahead of him takes his place."""
        first = self.match.game.winner
        one = next((one for one in self.match.here() if self.match.side(one) == first and one.arrived and not one.combat.dead), None)
        if one is None or one is self.wanted:
            return
        if self.wanted:
            self.clear(self.wanted)
        self.wanted, left = one, max(1.0, self.match.game.ends - time.monotonic())
        self.show(one, WANTED, 1)
        one.overshield.share(SHIELD, left)
        one.traits.favor("wanted", left, pace=PACE)

    def light(self, now):
        host = self.match.session
        for eid, (_, spot) in list(self.sparks.items()):
            one = next((one for one in self.match.here() if one.arrived and one.position and not one.combat.dead and math.dist(one.position, spot) < NEAR), None)
            if one:
                host.remove_entity(eid)
                del self.sparks[eid]
                self.next.append(now + AGAIN)
                one.more_ammo(pvp.HEAVY)
                one.abilities.faster(ENERGY)
                self.match.game.score(self.match.side(one), WORTH)
        for at in [at for at in self.next if now >= at]:
            taken = [key for key, _ in self.sparks.values()]
            players = [one.position for one in self.match.here() if one.position]
            free = [key for key, (_, spot) in self.places.items() if key not in taken and all(math.dist(spot, other) > NEAR for other in players)]
            if not free:
                break
            self.next.remove(at)
            key = random.choice(free)
            thing, spot = self.places[key]
            self.sparks[host.create_in_space(thing["Type"], {
                **contracts.empty(thing["Property"]), "name": SPARKS, "needOpenUI": False, "belongEtsName": thing.get("script", ""), "entityKey": key, "instanceID": key,
                "createTime": time.time(), "Status_state": 0, "occupyCamp": 0, "changingCamp": 0, "statusCode": 0, "entityIDList": [],
                "CProgress_point": 0.0, "CProgress_rate": 0.0, "CProgress_refreshTime": time.time()}, spot)] = key, spot


def rules(match):
    """Those of a match, or None if it is none of these."""
    of = kind(match.place)
    if of == ARSENAL:
        from arsenal import Arsenal
        return Arsenal(match)
    return Momentum() if of == CLONES else Hunt(match) if of == TAG else None
