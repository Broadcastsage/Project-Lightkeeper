"""Iron Medley (docs/pvp.md): the matches of Iron Bar with rules of their own, one of them each day. The rules in words are in the patch notes of 27 November
2025: https://www.playdestinyrising.com/patches/20251127/41119_1273481.html

The Clone Warriors: everybody is the same character, that of the day, and chooses his weapons at the beginning. Momentum: capturing a zone and defeating
others fill it, and then there is an overshield and the abilities come back faster.

From the client: which character it was on which day (ScheduleMultipleData 401005), and the window for the weapons (PvpCloneOccupyDataEntity)."""
import datetime
import functools
import time

import characters
import combat

CLONES = "PvpCloneOccupyDataEntity"  # DungeonData.dataEntity
SCHEDULE = 401005  # ScheduleMultipleData: `extra` has the character
CHOOSE = 15.0  # seconds that the window for the weapons stays open. Ours
KILL, CAPTURE = 0.34, 0.5  # how much of the Momentum they are. Ours
LASTS, SHIELD, FASTER = 10.0, 0.3, 0.05  # seconds, the overshield as a share of health and shield, and the energy of the abilities each second. Ours


def kind(place):
    return combat.table("DungeonData").get(str(place), {}).get("dataEntity")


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

    def add(self, one, share):
        now = time.monotonic()
        if one.combat.dead or self.until.get(one, 0.0) > now:
            return
        self.full[one] = self.full.get(one, 0.0) + share
        if self.full[one] >= 1:
            self.full[one], self.until[one], self.next[one] = 0.0, now + LASTS, now + 1
            one.overshield.share(SHIELD, LASTS)

    def died(self, one):
        for each in self.full, self.until, self.next:
            each.pop(one, None)

    def tick(self):
        now = time.monotonic()
        for one, until in list(self.until.items()):
            if now >= until:
                self.died(one)
            elif now >= self.next[one]:
                self.next[one] = now + 1
                one.abilities.faster(FASTER)
