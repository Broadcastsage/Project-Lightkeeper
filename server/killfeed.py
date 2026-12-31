"""What the players of a match hear about a kill (docs/pvp.md, "Medals and streaks").

Four messages of the client (DungeonComponent): SyncKillInfo is the line that everybody sees; SyncMyKillInfo is for the one who did it and those who
helped, and the client makes the medals and the announcer's words of it (PVPMainUIProxy._MyKillInfoUpdate); SyncRevengeInfo comes on top when he had
been killed by that player before; and SyncKeepKillInfo is the line about somebody who has not died for a while ("defeated 4 in a row").
The names of the fields are those of UConst.KillInfo. The times and numbers below are ours."""
import collections
import time

COMBO = 5.0  # seconds from one kill to the next for a double kill: PVPMainUIProxy counts with the same time (countMultiKill)
HELPED = 10.0  # who has hurt him in these last seconds has helped
STREAK = 3  # from so many in a row on it is told


class Feed:
    def __init__(self):
        self.row, self.combo = collections.Counter(), {}  # kills since his last death; (how many shortly after each other, when the last one was)
        self.hurts = collections.defaultdict(dict)  # {victim: {who has hurt him: when}}
        self.nemesis = {}  # {victim: who has killed him last}
        self.first = True

    def hurt(self, who, by):
        self.hurts[who][by] = time.monotonic()

    def died(self, who):
        """However it was: he has a new life."""
        self.row[who] = 0
        self.combo.pop(who, None)
        self.hurts.pop(who, None)

    def killed(self, who, by):
        """Returns what is special about it, those who have helped, whether it is revenge, and how many he has now in a row."""
        now = time.monotonic()
        helpers = [one for one, when in self.hurts.pop(who, {}).items() if one is not by and now - when < HELPED]
        number, last = self.combo.get(by, (0, 0.0))
        self.combo[by] = (number + 1 if now - last < COMBO else 1, now)
        special = {"killNum": self.combo[by][0], "shutDown": self.row[who] >= STREAK, "firstKill": self.first}
        self.first = False
        self.died(who)
        self.row[by] += 1
        revenge = self.nemesis.get(by) is who
        if revenge:
            del self.nemesis[by]
        self.nemesis[who] = by
        return special, helpers, revenge, self.row[by]
