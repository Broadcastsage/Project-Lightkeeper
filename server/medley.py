"""Iron Medley (docs/pvp.md): the matches of Iron Bar with rules of their own, one of them each day. The rules in words are in the patch notes of 27 November
2025: https://www.playdestinyrising.com/patches/20251127/41119_1273481.html

The Clone Warriors: everybody is the same character, that of the day. Momentum: capturing a zone and defeating
others fill it, and then there is an overshield and the abilities come back faster.

From the client: which character it was on which day (ScheduleMultipleData 401005)
and the bar of the Momentum: it shows two buffs of the player (PVPStrengthUI)."""
import datetime
import functools
import time

import characters
import combat

CLONES = "PvpCloneOccupyDataEntity"  # DungeonData.dataEntity
SCHEDULE = 401005  # ScheduleMultipleData: `extra` has the character
KILL, CAPTURE = 0.34, 0.5  # how much of the Momentum they are. Ours
BAR, MOMENTUM, FULL = 2600, 2766, 100  # PVPStrengthUI: STRENGTH_BUFF_COUTER, STRENGTH_BUFF, STRENGTH_COUNT_FULL
LASTS, SHIELD, FASTER = 10.0, 0.3, 0.05  # seconds, the overshield as a share of health and shield, and the energy of the abilities each second. Ours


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


def hero(place, day=None):
    """Who everybody is on this map, or None. The event is over, so its days go round and round (ours)."""
    if kind(place) != CLONES or not heroes():
        return None
    return heroes()[(day or datetime.date.today()).toordinal() % len(heroes())]


class Momentum:
    """That of all players of a match."""
    def __init__(self):
        self.full, self.until, self.next = {}, {}, {}  # one -> how full, 0 to 1; until when he is in it; when his abilities get the next bit
        self.shown = {}  # one -> {buff: how many the client has}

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

    def died(self, one):
        for each in self.full, self.until, self.next:
            each.pop(one, None)
        for buff in BAR, MOMENTUM:
            self.show(one, buff, 0)

    def left(self, those):
        """Only those still play. The others lose the bar."""
        for one in [one for one in self.shown if one not in those]:
            self.died(one)
            del self.shown[one]

    def tick(self):
        now = time.monotonic()
        for one, until in list(self.until.items()):
            if now >= until:
                self.died(one)
            elif now >= self.next[one]:
                self.next[one] = now + 1
                one.abilities.faster(FASTER)
