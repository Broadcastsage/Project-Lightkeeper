"""Players who look for the same strike find each other (docs/crew.md).

Whoever taps START MATCHING is a party of one. While it is open, it takes in others who look for something that it could play, too. It closes when it is
full, or when the time is over after which the live server took bots (enableBotTime). Then everybody sees the same window with READY, and they travel
together: the first one is the host (crew.py). If nobody else is online, or somebody plays Offline, there is nothing to wait for."""
import math
import time

import bots
import cordon
import ironbar
import missions
import pvpbots
import prey
import raiders
import rivals
import social
import strikes

ALONE = 3.0  # seconds that the search takes if there is nobody else. Ours
HANDS = {"gun", "duel", "ride"}  # steps of a mission with something that one player holds (courses.py)
FAILED = 2  # Match_avatarState of somebody who has said no


def size(strike):
    """How many can play an activity together here. Those with rules of their own (strikes.GAMES) and those in which somebody has to
    carry something that crew.py does not know are for one player still."""
    rules, dungeon = strikes.rules(strike), strikes.course(strike)
    if rules.get("gameplayType") == 28 and rules.get("enableMatch"):  # Shadowshaper
        return rules["teamNum"]
    if rules.get("gameplayType") in missions.SOLO_ROUTES:
        return 1
    if strikes.game(strike) == "ironbar":
        return rules["maxTeamAvatarNum"] * rules["teamNum"]
    if strikes.game(strike) == "trove":
        return rivals.size(strike)
    if strikes.game(strike) in ("prey", "leviathan", "legacy"):
        return rules.get("maxTeamAvatarNum") or 1
    if strikes.game(strike) or dungeon not in strikes.COURSES and any(
            HANDS & step.keys() for step in missions.plan(dungeon) or ({"ride": None},)):
        return 1
    return rules.get("maxTeamAvatarNum") or 1


class Party:
    """The first of `members` (Strikes) leads it: his plan decides, and the others follow what is written here."""
    def __init__(self, one, wanted):
        self.members, self.wanted = [one], list(wanted)  # wanted: the strikes that all of them would play
        self.since = time.monotonic()
        self.strike, self.gone, self.off = None, False, False  # what they play, from when they are found; somebody has said no; they travel
        self.no = None  # who has said no
        self.bots = []  # those who take the empty places (races.BOTS)

    @property
    def open(self):
        return self.strike is None and len(self.members) < min(map(size, self.wanted))

    def wait(self):
        """Seconds until it goes without the empty places."""
        lead = self.members[0].session
        if strikes.game(self.wanted[0]) == "ironbar" and not ironbar.opponents(self.wanted[0], [one.session for one in self.members]):
            if not ironbar.bots(self.wanted[0]):
                return math.inf  # nobody to play against
        team = [lead, *lead.strikes.fireteam.mates()]
        others = [one for one in social.sessions.values() if one not in team and social.online(str(one.avatar["roleid"]))]
        if lead.offline or not lead.strikes.voting or size(self.wanted[0]) < 2 or not others and all(one.session in team for one in self.members):
            return ALONE
        return max(ALONE, strikes.rules(self.wanted[0]).get("enableBotTime", 14))

    def fill(self):
        """What they play is chosen: bots take the empty places, if the activity had them on the live server (enableAI) and they have looked for others.
        Not where a mode has rules of its own: there they do not know what to do."""
        rules = strikes.rules(self.strike)
        if strikes.game(self.strike) == "ironbar":
            self.bots = pvpbots.names(max(0, ironbar.bots(self.strike) - len(self.members)))
        elif strikes.game(self.strike) == "trove":
            self.bots = raiders.names(rivals.bots(self.strike, len(self.members)))
        elif self.members[0].voting and rules.get("enableAI") and not strikes.game(self.strike) and rules.get("gameplayType") != cordon.TYPE:
            self.bots = bots.names(max(0, size(self.strike) - len(self.members)))

    def everybody(self, what):
        for one in self.members:
            what(one)

    def tell_number(self):
        for one in self.members:
            one.session.set_props(one.session.avatar_id, {"Match_matchCount": len(self.members)})

    def said(self, who, state):
        """One of them is ready, or not. All see it."""
        for one in self.members:
            one.session.set_attr(one.session.avatar_id, ["Match_avatarState", who.session.avatar_id.decode()], state)

    def leave(self, who):
        """One of them does not want to any more, or is not there any more. Those who are still looking go on; at the window with READY the party
        is over, and the others look again."""
        if self.off or who not in self.members:
            return
        if self.strike is not None:
            self.gone, self.no = True, self.no or who
        self.members = [one for one in self.members if one is not who]
        if self.strike is None:
            self.tell_number()


def same(one, other):
    """Whether two who want to play the same could go together. In Operation Cordon the tower and the stage are not in the activity."""
    return one.voting and other.voting and (one.session.cordon.wish == other.session.cordon.wish or not any(
        strikes.rules(strike).get("gameplayType") == cordon.TYPE for strike in other.party.wanted))


def fits(strike, sessions):
    """Whether they can be teams without taking a fireteam apart."""
    rules = {"ironbar": ironbar.fits, "trove": rivals.fits}.get(strikes.game(strike))
    return not rules or rules(strike, sessions)


def join(one, wanted, mates=()):
    """The party for somebody who begins to look: one that fits, or his own. mates: those of his fireteam, who come along."""
    if not one.session.offline:
        for other in social.sessions.values():
            party = other.strikes.party
            if not party or not party.open or one in party.members or other.offline or not same(one, other.strikes) or not social.online(str(other.avatar["roleid"])):
                continue
            both = [strike for strike in party.wanted if strike in wanted and fits(strike, [member.session for member in [*party.members, one, *mates]])]
            if both and len(party.members) + len(mates) < min(map(size, both)):
                party.wanted = both
                party.members += [one, *mates]
                party.tell_number()
                return party
    party = Party(one, wanted)
    party.members += mates
    return party
