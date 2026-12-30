"""The large detectors of Shifting Gates (docs/shifting_gates.md; in the client "TroveMiner"). There is one in each sector. At a certain time of the
match all three begin to work by themselves, and throw out Data every five seconds, until they stop. Enemies come."""
import random
import re
import time

import gate
import missions
import surprises

WORKS, EVERY = 75.0, 5.0  # destroyTimeAfterActive and activeInterval of the detector in the level script: seconds
AROUND = 6.0, 12.0  # where its Data falls (minRadius, radius): metres
FIRST, YIELD = 75.0, 7  # seconds of the match until they begin, and how much Data at a time (from a recording)
WAVES, NUMBER = (0.0, 25.0, 50.0), 3  # when enemies come, and how many at each of two spots; ours
ACTIVE = 2  # Status_state


class Detector:
    """That of the sector that the player is in, and the clocks of all three. trove: the match (trove.Trove)."""
    def __init__(self, trove):
        self.trove, self.session = trove, trove.session
        self.things = {}  # {name: (key, thing)} of the level scripts
        self.there = {}  # name -> entity; when it works
        self.times, self.clocks = [], []  # when they begin (time.time()); keys of those whose clock the client shows
        self.begun, self.drops, self.waves = 0.0, 0.0, []  # when it has begun, when there is more Data, and when enemies come

    def begin(self, start):
        """start: time.time() of the first second of the match."""
        self.things = self.trove.things
        self.times = [start + FIRST]
        if self.trove.event == surprises.STREAM:
            self.times.append(self.trove.ends - self.trove.FINAL)

    def clear(self):
        """It is over, or he leaves the sector."""
        for eid in self.there.values():
            self.session.remove_entity(eid)
        if self.there:
            self.trove.mark(self.icon, False)
        self.there, self.waves = {}, []

    def stop(self):
        """All three are over."""
        self.clear()
        for key in self.clocks:
            self.session.set_attr(self.trove.data, ["activeMiners", key], None)
        self.clocks = []

    def named(self, *endings, sector=None):
        """Names of things of the detector in a sector: the script calls them "矿机-A区域", "A-矿机常驻" and the like."""
        return [name for name in self.things if name and (sector or self.trove.sector) in name and "矿机" in name and name.endswith(endings)]

    @property
    def icon(self):
        return self.trove.icon_of(self.things[self.named("区域")[0]][0])

    def make(self, name, **props):
        self.there[name] = self.trove.make(name, **props)

    def show(self, begun):
        """The clocks of all three."""
        for sector in self.trove.SECTORS:
            key = self.things[self.named("区域", sector=sector)[0]][0]
            self.session.set_attr(self.trove.data, ["activeMiners", key], {"entityKey": key, "startTime": begun, "endTime": begun + WORKS},
                                  gate.PROP_AMAP)
            self.clocks.append(key)

    def appear(self, begun, now):
        """That of his sector: at the beginning, or when he comes while it works."""
        self.begun, self.drops = begun, begun + EVERY * (int((now - begun) / EVERY) + 1)
        self.waves = [begun + after for after in WAVES if begun + after > now - EVERY]
        miner = self.named("区域")[0]
        self.make(miner, charid=self.things[miner][1]["Property"]["charid"], Status_state=ACTIVE, nextDropTime=self.drops)
        for name in self.named("刚刷出", "矿机常驻", "占领特效"):
            self.make(name)
        self.trove.mark(self.icon, True)

    def tick(self):
        now = time.time()
        begun = next((begins for begins in self.times if begins <= now < begins + WORKS), None)
        if begun is None:
            if self.clocks:
                self.stop()
            return
        if not self.clocks:
            self.show(begun)
        if not self.there:
            self.appear(begun, now)
        self.give(now)

    def spots(self):
        """Where there is one."""
        return [missions.place(self.things[name][1]) for name in self.there if name in self.named("区域")]

    def give(self, now):
        miner = self.named("区域")[0]
        if now >= self.drops:
            self.drops = self.begun + EVERY * (int((now - self.begun) / EVERY) + 1)  # what fell while he was away is gone
            self.session.set_props(self.there[miner], {"nextDropTime": self.drops})
            x, y, z = missions.place(self.things[miner][1])
            number = YIELD * (2 if self.trove.double else 1) * (2 if self.trove.event == surprises.STREAM else 1)
            self.trove.drop(number, (x, y, z), AROUND)
            self.session.research.happened("AddDrop", number, itemID=self.trove.PIECE, reason="TroveMiner")  # that he picks it up is not checked
        if self.waves and now >= self.waves[0]:
            self.waves.pop(0)
            for spot in random.sample(self.trove.stands(re.compile(rf"{self.trove.sector}-矿机-(基础|额外)-\d")), 2):
                self.trove.guard(spot, NUMBER)
