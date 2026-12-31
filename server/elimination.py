"""Elimination (docs/pvp.md): two teams of three, in rounds. Who falls stays down until a teammate helps him up, and the team that is all down loses the
round. If both still stand after the time, the zone in the middle opens, and it decides. Only the rounds are here; the match around them is in ironbar.py.

From the client: DungeonData 400103 (winScore 4, maxRound 10, roundTime 90, roundExtraTimeLimit 30, roundDelayResultTime 5, roundresultTime 6),
`curRound` (DungeonEliminationDataEntity), ShowBattleResultIcon with isRound, and TurnBasedResult, which closes that window again."""
import math
import time

import combat
import control
import crew
import pvpbots
import revive

ENTITY = "DungeonEliminationDataEntity"  # DungeonData.dataEntity


def plays(place):
    return combat.table("DungeonData").get(str(place), {}).get("dataEntity") == ENTITY


class Helper(revive.Revive):
    """The part of a bot in it: he helps up the one whom Rounds.care sends him to."""
    def help(self, who, now):
        if self.wish is None and self.who is None:
            self.wish = who, who.strikes.deaths, now + revive.WAITS

    def done(self):
        who = self.who
        self.stop()
        who.log(f"revive: {self.session.avatar['name']} has helped him")
        if math.dist(who.position, who.combat.ghost) > revive.BESIDE:
            who.teleport(who.combat.ghost, who.yaw)
        who.combat.stand_up(who.yaw)


class Rounds(control.Control):
    """The points are the rounds that a team has won. match: ironbar.Match"""
    def __init__(self, match, camps, zones, now, numbers):
        self.match, self.numbers = match, numbers
        self.seconds, self.pause = float(numbers.get("roundTime", 90)), float(numbers.get("roundDelayResultTime", 5))
        self.board, self.most = float(numbers.get("roundresultTime", 6)), numbers.get("maxRound", 10)
        super().__init__(camps, zones, now, numbers.get("winScore", 4), self.seconds, float(numbers.get("roundExtraTimeLimit", 30)))
        self.goes = {}  # bot -> the teammate whom he goes to help
        for bot in match.squad.here:
            bot.others.revive = Helper(bot)
        self.round, self.shows, self.again = 1, None, None  # shows: when the result of the round is on the screen; again: when the next one begins

    def killed(self, camp):
        """A kill is no point here."""

    def standing(self):
        those = [one for one in self.match.here() if not one.combat.dead]
        return {camp: sum(self.match.side(one) == camp for one in those) for camp in self.points}

    def tick(self, now, there):
        if self.over:
            return []
        if self.again is not None:
            self.wait(now)
            return []
        self.care(now)
        seconds, self.last, alive = now - self.last, now, self.standing()
        for name, zone in self.zones.items():
            if camp := zone.tick(seconds, there.get(name, {}) if self.longer else {}):  # before the extra time it is closed
                self.won(camp, now)
                return [(name, camp)]
        left = [camp for camp, number in alive.items() if number]
        if len(left) < 2:
            self.won(left[0] if left else None, now)
        elif now >= self.ends:
            if self.longer:  # nobody has got the zone: the team with more on their feet. Ours
                best = max(alive.values())
                first = [camp for camp, number in alive.items() if number == best]
                self.won(first[0] if len(first) == 1 else None, now)
            else:
                self.longer, self.ends = True, now + self.extra
        return []

    def care(self, now):
        """The nearest bot goes to a teammate who is down, one to each. Ours"""
        down = [one for one in self.match.here() if one.combat.dead]
        self.goes = {bot: who for bot, who in self.goes.items() if who in down and not bot.combat.dead}
        for who in down:
            if who in self.goes.values() or who.others.revive.by:
                continue
            free = [bot for bot in self.match.squad.here if not bot.combat.dead and bot not in self.goes and self.match.side(bot) == self.match.side(who)]
            if free:
                bot = min(free, key=lambda bot: math.dist(bot.position, who.combat.ghost))
                self.goes[bot], bot.thinks = who, 0.0
        for bot in self.match.squad.here:
            if bot in self.goes and math.dist(bot.position, self.goes[bot].combat.ghost) < pvpbots.HELPS:
                bot.others.revive.help(self.goes[bot], now)
            bot.others.revive.tick(now)

    def won(self, camp, now):
        """The round is over. camp: None if nobody has won it."""
        if camp is not None:
            self.points[camp] += 1
        self.match.session.log(f"elimination: round {self.round} for {camp}, {self.points}")
        if max(self.points.values()) >= self.wins or self.round >= self.most:
            self.over = True
            return
        for one in self.match.everybody():
            one.others.pvp.over = True
        for bot in self.match.squad.here:
            if bot.others.revive.who:
                bot.others.revive.stop()
            bot.others.revive.wish = None
        self.goes = {}
        self.last_won = camp or 0
        self.shows, self.again = now + self.pause, now + self.pause + self.board

    def wait(self, now):
        if self.shows is not None and now >= self.shows:
            self.shows = None
            self.match.session.entity_call("ShowBattleResultIcon", {"isRound": True, "winnerCamp": self.last_won, "allScore": dict(self.points)}, False,
                                            eid=self.match.data)  # False: reConnect
        if now >= self.again:
            self.next(now)

    def next(self, now):
        """The next one: all are on their feet again, where they have begun."""
        match, self.again, self.longer = self.match, None, False
        self.round, self.last, self.ends = self.round + 1, now, now + self.seconds
        for zone in self.zones.values():
            zone.__init__()
        match.session.entity_call("TurnBasedResult", {"allScore": dict(self.points)}, eid=match.data)
        for camp, (spot, yaw) in zip(match.camps, match.beginnings()):
            for number, one in enumerate(one for one in match.team[camp] if one in match.everybody()):
                one.back = spot, yaw
                one.teleport(crew.beside(spot, yaw, number), yaw)
                if one.combat.dead:
                    one.combat.stand_up(yaw)
                else:
                    one.combat.show(**one.combat.full)
                if one.ammo:
                    one.arm()
                one.others.pvp.over = False
        if match.squad.here:
            match.squad.gather()
        match.tell(curRound=self.round, extraTime=0, endTime=time.time() + self.seconds)
