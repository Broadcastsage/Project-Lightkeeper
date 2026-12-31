"""Shifting Gates against other fireteams (docs/shifting_gates.md): what is the same for all players of a match.

Up to six teams of three are spread over three sectors, so it is not as in a strike (crew.py), where everything runs in the session of one player.
Each has his own course of the match (trove.Trove), in the same copy of the place. Here is what they have together: the teams and their scores, the
clock, what chance has decided (draw), the enemies (camps.py: the first one who comes near a group has it, the others are its guests), and the Data
on the ground, which belongs to whoever takes it first.

From the client: `troveScore` has each camp with teamScore, preScore, ranking and blueprints (TroveDataEntity._OnTroveScoreChanged), and the reward
counts the Data of the whole team, its place, and the rivals that the player has defeated (GetExtraRewardPlayerData)."""
import math
import random
import time

import combat
import surprises

CAMPS = 101,  # ActivityRuleData.teamCamp has more of them for a real match
WAIT = 60.0  # seconds that a match waits for somebody who is still loading. Ours
SILENT = 15.0  # seconds without a word from a client: he does not count for the others any more, as in others.py

LEFT = 60.0  # seconds that a match must still go on for somebody to come back into it: he has to load, and to go through a gate. Ours
SEATS = {}  # the id of a character -> the last match that he was in


def role(session):
    """Who plays, also after another login (crew.role)."""
    return str(session.avatar.get("roleid"))


def lost(session):
    """The match that he was in when he lost the connection, if it still goes on: its clock runs without anybody, so he may have been alone. Who has
    left by the door is in no match any more (Trove.leave). Who loses it again on his way back is still coming."""
    match = SEATS.get(role(session))
    old = match and match.seats[role(session)]
    if match and old is not session and old.proto is session.proto and match in (old.trove.match, old.trove.coming) and match.ends and time.time() < match.ends - LEFT:
        return match


def rule(gameplay):
    return combat.table("ActivityRuleData").get(str(gameplay), {})


def size(gameplay):
    return (rule(gameplay).get("maxTeamAvatarNum") or 1) * (rule(gameplay).get("teamNum") or 1)


def teams(groups, camps, most):
    """{camp: [...]}, or None if they do not fit. Who came together stays together. As long as there are camps, everybody else is a rival: that is ours."""
    found = {camp: [] for camp in camps}
    for group in sorted(groups, key=len, reverse=True):
        free = [camp for camp in camps if len(found[camp]) + len(group) <= most]
        if not free:
            return None
        found[min(free, key=lambda camp: len(found[camp]))] += group
    return found


def together(sessions):
    """The fireteams among them."""
    import ironbar  # it has the bots, and they have this module
    return ironbar.together(sessions)


def fits(gameplay, sessions):
    return teams(together(sessions), rule(gameplay).get("teamCamp") or CAMPS, rule(gameplay).get("maxTeamAvatarNum") or 1) is not None


def bots(gameplay, players):
    """How many bots come into a match with so many players: they take all empty places, if the live game had them there."""
    return max(0, size(gameplay) - players) if rule(gameplay).get("enableAI") else 0


class Match:
    def __init__(self, gameplay, sessions, bots=0):
        import raiders  # it needs the bots, and they have this module
        self.first, self.gameplay = sessions[0], gameplay
        self.seats = {role(one): one for one in sessions}
        self.kept = {}  # who has come back -> what he had (rejoin)
        SEATS.update(dict.fromkeys(self.seats, self))
        camps, most = rule(gameplay).get("teamCamp") or CAMPS, rule(gameplay).get("maxTeamAvatarNum") or 1
        self.seed = random.random()
        self.event = self.draw("event").choice(surprises.WHOLE)  # TroveGameplayEventData: what holds for the whole match
        self.squad = raiders.Squad(self, bots, next(iter(rule(gameplay).get("dungeonList") or []), None))
        placed = teams([*together(sessions), *([bot] for bot in self.squad.here)], camps, most) or {camps[0]: [*sessions]}
        self.teams = {camp: those for camp, those in placed.items() if those}
        self.camps = {one: camp for camp, those in self.teams.items() for one in those}  # also of those who have left
        for bot in self.squad.here:
            bot.trove.camp = self.camps[bot]
            bot.others.pvp.enter(self.camps[bot], self.killed)
        self.many, self.contest = len(sessions) > 1, len(self.teams) > 1  # several players; several teams
        self.stored, self.nuclei = dict.fromkeys(self.teams, 0), dict.fromkeys(self.teams, 0)
        self.reached = {camp: number for number, camp in enumerate(self.teams)}  # when each came to its score: the first one is ahead
        self.told = {camp: self.score(camp) for camp in self.teams}
        self.waiting, self.since, self.ends = [], None, None  # who is there; since when; the end of the match (time.time())
        self.standing, self.gone = {}, {}  # sector -> {name: a group that is there}; {name: when it is there again}
        self.target, self.next = {}, {}  # sector -> its High-Value Target; when there is another one
        self.deeds, self.turns, self.later = {}, {}, {}  # the quests, (sector, side) -> contracts.Deed; how many are done there; when the next one comes
        self.fights = {}  # sector -> the fight with its Prime Anomaly (anomaly.Fight)
        self.covers = {}  # sector -> its weapons under a cover: [whether that is gone, keys of those that somebody has taken]
        self.piles = {}  # number of a piece on the ground -> {session: the number that it has for him}
        self.spots = {}  # one number of each piece -> (what, spot, sector, since when)

    def draw(self, what):
        """Chance, but the same for all players: a random.Random that depends on the match and on what it is for."""
        return random.Random(f"{self.seed} {what}")

    # ---- who is in it ----
    def members(self):
        """The players who have not left."""
        return [one for one in self.camps if not getattr(one, "bot", False) and one.trove.match is self and not one.over]

    def here(self):
        now = time.monotonic()
        return [one for one in self.members() if one.arrived and one.position and now - one.last_seen < SILENT]

    def inside(self, sector):
        return [one for one in self.here() if one.trove.sector == sector]

    def leads(self, session):
        """Whether he is the one who does it for all in his sector."""
        return next(iter(self.inside(session.trove.sector)), session) is session

    def beside(self, session):
        """Which one of his team he is, from 0."""
        return self.teams[self.camps[session]].index(session)

    def rejoin(self, session):
        """He has logged in again, and takes the place of his old session. What he has stored and done still counts; of what he carried he loses as
        much as if he had died, and nothing lies there. That is ours. Returns the old session."""
        old = self.seats[role(session)]
        camp, mine = self.camps[old], old.trove
        if mine.data:
            mine.clear()
        self.kept[session] = self.kept.pop(old, None) or (  # he had not even arrived again: nothing is lost twice
            mine.carried - self.falls(mine.carried)[0], mine.stored, mine.beaten, old.strikes.kills, old.strikes.deaths, old.strikes.counts)
        mine.match, mine.coming, mine.plan = None, None, None
        self.camps[session] = camp  # the old one stays in there: he may have done a quest
        self.teams[camp] = [session if one is old else one for one in self.teams[camp]]
        self.seats[role(session)] = session
        if self.first is old:
            self.first = session
        return old

    def welcome(self, session, old):
        """He is there again: the pages of the others show him instead of the old one."""
        for one in self.members():
            if one is not session and one.trove.data:
                one.set_attr(one.trove.data, ["avatarInfo", old.avatar_id.decode()], None)
                one.set_attr(one.trove.data, ["avatarInfo", session.avatar_id.decode()], session.strikes.player())
        self.tell()

    # ---- the clock ----
    def begins(self, session, film):
        """He is there. Returns whether the match can begin: all are, or it has waited long enough. film: seconds until he can see it."""
        now = time.monotonic()
        if self.ends is None:
            self.since = self.since or now
            if all(one is not session for one, _ in self.waiting):
                self.waiting.append((session, film))
            missing = [one for one in self.members() if all(one is not other for other, _ in self.waiting)]
            if missing and now < self.since + WAIT:
                return False
            self.ends = time.time() + session.trove.TOTAL + max(seconds for _, seconds in self.waiting)
        return True

    # ---- the score ----
    def score(self, camp):
        return {"campID": camp, "teamScore": self.stored[camp], "preScore": sum(one.trove.carried for one in self.teams[camp] if one.trove.match is self),
                "ranking": self.place(camp), "blueprints": self.nuclei[camp]}

    def place(self, camp):
        """From 1 on. With as much Data the team that had it first is ahead; that is ours."""
        return 1 + sorted(self.stored, key=lambda one: (-self.stored[one], self.reached[one])).index(camp)

    def store(self, camp, number):
        self.stored[camp] += number
        self.reached[camp] = max(self.reached.values()) + 1

    def tell(self):
        """What has changed, for everybody."""
        for camp, before in self.told.items():
            now = self.told[camp] = self.score(camp)
            for name in now:
                if now[name] != before[name]:
                    for one in self.members():
                        if one.trove.data:
                            one.trove.tell_score(camp, name, now[name])

    # ---- what lies on the ground ----
    def lay(self, session, item, spot):
        """Everybody in the sector sees it."""
        pile = {one: one.rewards.lay(item, spot) for one in dict.fromkeys([session, *self.inside(session.trove.sector)])}
        for uid in pile.values():
            self.piles[uid] = pile
        self.spots[pile[session]] = item, tuple(spot), session.trove.sector, time.monotonic()

    def took(self, session, uid):
        """He has taken it: for the others it is gone."""
        for one, number in self.piles.get(uid, {}).items():
            self.piles.pop(number, None)
            self.spots.pop(number, None)
            if one is not session and one.trove.match is self:
                one.rewards.remove(number)

    def lying(self):
        """The Data on the ground: {number: (spot, sector, since when)}"""
        import trove  # it has this module
        for uid in [uid for uid in self.spots if not any(number in one.rewards.ground for one, number in self.piles.get(uid, {}).items())]:
            del self.spots[uid]  # it has been there too long
        return {uid: found for uid, (item, *found) in self.spots.items() if item in trove.DATA}

    def take(self, uid):
        """A bot takes a piece. Returns what it was."""
        item, pile = self.spots.pop(uid, (None,))[0], self.piles.get(uid, {})
        for one, number in pile.items():
            self.piles.pop(number, None)
            if one.trove.match is self:
                one.rewards.remove(number)
        return item

    def terminals(self):
        """Where one can store Data now."""
        return next(({*one.trove.terminals.values()} for one in self.members() if one.trove.terminals), set())

    # ---- what holds for the whole match, and is about players (surprises.py) ----
    def falls(self, carried):
        """Somebody has died who carried so much Data: (how much he loses, how much lies there). Proliferating Echoes: "Lightbearers drop all Data on
        death, and the quantity dropped is multiplied by 1.5"."""
        import trove  # it has this module
        if self.event != surprises.ECHOES:
            return (min(trove.LOST, carried),) * 2
        more = combat.table("TroveGameplayEventData").get(str(self.event), {}).get("args", {}).get("extraRatio", 0.5)
        return carried, int(carried * (1 + more))

    def close(self, one):
        """Close Range Support: whether somebody of his team is near, player or bot. That neither may be down is ours."""
        return (self.event == surprises.CLOSE and one.trove.sector is not None and not one.combat.dead and one.position is not None and
                any(mate is not one and mate.trove.sector == one.trove.sector and not mate.combat.dead and math.dist(mate.position, one.position) <= surprises.ALLY
                    for mate in [*self.here(), *self.squad.here] if self.camps[mate] == self.camps[one]))

    # ---- against each other ----
    def killed(self, who, by, weapon, weak, skill=None):
        """pvp.py: a player has defeated a rival. What that one carried lies there (Trove.fallen)."""
        by.trove.beaten += 1
        if who in self.squad.here:
            self.squad.fallen(who, by)
            if by in self.squad.here:
                return
        by.log(f"shifting gates: defeated {who.avatar.get('name')}")
