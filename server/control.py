"""The rules of Control, as Iron Bar plays it (docs/pvp.md): two teams, three zones, and who has 100 points first wins. Only the rules: who stands where
and who has shot whom comes from outside, and what the clients see of it is made elsewhere.

From the client: DungeonData 400101 (winScore 100, stdFinishTime 300, extraTimeLimit 30), the states of a zone (UConst.OccupyStatus) and PVPResult.
What a kill and a zone are worth is that of Control in Destiny 2; for Rising nobody has written it down. The seconds of a capture are ours."""

NONE, OCCUPYING, CONTEST, DECAY, FINISH = range(5)  # UConst.OccupyStatus
CAPTURE = 8.0  # seconds that one player needs for a zone that belongs to nobody. Ours
HELP, MOST = 0.5, 3  # each other one there makes it faster by so much, up to so many. Ours
CLAIM = 1  # points for a zone


class Zone:
    def __init__(self):
        self.owner = 0  # camp that has it
        self.taker, self.done = 0, 0.0  # camp that is taking it, and how much of it is done, 0 to 1
        self.status = NONE

    def tick(self, seconds, there):
        """there: {camp: how many of it are in the zone}. Returns the camp that has just got it, or None."""
        there = {camp: number for camp, number in there.items() if number}
        if len(there) > 1:
            self.status = CONTEST  # nobody gets on
            return None
        speed = seconds / CAPTURE
        if not there:
            self.fade(speed)
            return None
        (camp, number), = there.items()
        speed *= 1 + HELP * (min(number, MOST) - 1)
        if camp == self.owner or self.taker not in (0, camp):  # first what the others have done goes away
            self.fade(speed)
            return None
        self.taker, self.status, self.done = camp, OCCUPYING, self.done + speed
        if self.done < 1:
            return None
        self.owner, self.taker, self.done, self.status = camp, 0, 0.0, FINISH
        return camp

    def fade(self, speed):
        self.done = max(0.0, self.done - speed)
        if self.done:
            self.status = DECAY
        else:
            self.taker, self.status = 0, FINISH if self.owner else NONE


class Control:
    def __init__(self, camps, zones, now, wins=100, seconds=300.0, extra=30.0):
        """now: when it begins. zones: their names."""
        self.zones, self.points = {name: Zone() for name in zones}, dict.fromkeys(camps, 0)
        self.wins, self.ends, self.extra = wins, now + seconds, extra
        self.last, self.longer, self.over = now, False, False

    def held(self, camp):
        return sum(zone.owner == camp for zone in self.zones.values())

    def worth(self, camp):
        """Points for a kill: more with most of the zones, and still more with all."""
        held = self.held(camp)
        if not self.zones:
            return 1
        return 3 if held == len(self.zones) else 2 if held * 2 > len(self.zones) else 1

    def score(self, camp, points):
        if self.over:
            return
        self.points[camp] = min(self.wins, self.points[camp] + points)
        if self.points[camp] >= self.wins or self.longer and self.winner:  # after the time the first point decides
            self.over = True

    def killed(self, camp):
        """One of this team has shot somebody of another one."""
        self.score(camp, self.worth(camp))

    def tick(self, now, there):
        """there: {name of the zone: {camp: how many}}. Returns [(name, camp)] of the zones that somebody has just got."""
        if self.over:
            return []
        seconds, self.last, taken = now - self.last, now, []
        for name, zone in self.zones.items():
            if camp := zone.tick(seconds, there.get(name, {})):
                taken.append((name, camp))
                self.score(camp, CLAIM)
        if not self.over and now >= self.ends:
            if self.winner or self.longer or not self.extra:
                self.over = True
            else:
                self.longer, self.ends = True, self.ends + self.extra
        return taken

    @property
    def winner(self):
        """The camp that is ahead, or None."""
        best = max(self.points.values())
        first = [camp for camp, points in self.points.items() if points == best]
        return first[0] if len(first) == 1 else None
