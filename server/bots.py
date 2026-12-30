"""Bots for the empty places of a team (docs/bots.md).

A bot is no session: he has no client, and can never be the host. He belongs to the mission (Crew.bots of the host) and stays when only the player of the
host goes. For the clients he is an entity of the class Avatar, as another player is (others.py); as a Robot he has no body.

He walks where the player he follows has walked, so he needs no knowledge of the place. How he follows, looks and is called is ours: what the live bots
did was in their server.

Not used by the search yet (matches.py). DRGATE_BOTS=2: a strike is filled up with so many, to look at them."""
import base64
import collections
import itertools
import math
import os
import time
import types

import gate
import races

SIZE = 3  # of a team, if nobody says anything else
GAP, APART = 2.5, 1.5  # metres between the player and the first bot, and from one bot to the next
STEP = 0.5  # metres that the player goes until his place is worth remembering
JUMP = 8.0  # metres between two of his places: that was no walking, he has been taken somewhere
LOST = 40.0  # metres of way that a bot may be behind. After that he is put next to the player
RUN, HURRY = 6.8, 9.0  # metres per second: speed of a live bot (RobotPrefab); faster than a player, to catch up
FAR = 8.0  # metres too many from which on he hurries
RUNS, STANDS = "runs", "stands"
SLOW, STILL = 4.0, 0.2  # metres per second: slower than the first is no run, and faster than the second no standing
STRETCH, SETTLED = 2.1, 0.5  # seconds of running that are kept: in a recording the steps begin anew after so many. How long he has to have done it before that
PAUSE = 0.5  # seconds without news from his client, after which a stretch begins anew
HEALTH = {"hp": 250.0, "shield": 500.0}  # as the bots of the races
CAMP = 2  # that of the players
WEAPONS = {"emptyhand": "aw00000", "kinetic": "aw14c01", "energy": "aw15c01"}
FACE = {"dataVersion": [1], "face": ["fh01"], "hairColor": [105], "faceColor": [10201], "hair": ["hch00"]}


class Moves:
    """How the body of a bot moves: he has no client to say it (PositionInfo.sextra, docs/others.md), so he does what a player of the team has done. While
    somebody runs, his client says ten times a second how far he is in his steps: a single moment would freeze the bot, so a whole stretch is kept, and
    he does it again and again at its pace. Who stands still says it a few times and then nothing more: of that the last one is enough."""
    def __init__(self):
        self.known = {}  # {RUNS or STANDS: [(seconds from its beginning, body)]}
        self.spot, self.last = None, 0.0  # where that player was, and when
        self.doing, self.since, self.now = None, 0.0, []

    def learn(self, spot, body, now):
        """The client of a player has said how his body moves. spot: where he is, or None if it is nothing for a bot, a jump for instance. The client
        does not say how fast he is."""
        known, seconds = self.spot, now - self.last
        self.spot, self.last = spot and tuple(spot), now
        if spot is None or known is None or seconds <= 0:
            self.doing = None
            return
        speed = math.dist(known, spot) / seconds
        doing = RUNS if speed >= SLOW else STANDS if speed <= STILL else None
        if doing != self.doing or doing == RUNS and seconds > PAUSE:
            self.doing, self.since, self.now = doing, now, []
        begins = self.since + SETTLED
        if doing is None or now < begins:
            return
        if doing == STANDS:
            self.known[doing] = [(0.0, body)]
        elif doing not in self.known:
            self.now.append((now - begins, body))
            if now >= begins + STRETCH:
                first = self.now[0][0]
                self.known[doing] = [(at - first, one) for at, one in self.now]

    def body(self, doing, seconds):
        """What it is after so many seconds, or nothing as long as nobody has shown it."""
        those = self.known.get(doing)
        if not those:
            return b""
        at = seconds % (those[-1][0] or 1.0)
        return next(one for when, one in reversed(those) if when <= at)


class Bot:
    """Has what the server asks of a player who is seen by others, and what a match needs of him."""
    over, arrived, settled, landed = False, True, True, True

    def __init__(self, name, role, body, position, yaw):
        self.avatar_id = base64.b64encode(gate.object_id())
        self.avatar = {"name": name, "roleid": self.avatar_id.decode()}
        self.position, self.yaw = tuple(position), yaw
        self.combat = types.SimpleNamespace(dead=False, life=dict(HEALTH), full=dict(HEALTH), ghost=None)
        self.sparrow = types.SimpleNamespace(eid=None, ridden=None, seen=None, spot=None)
        self.strikes = types.SimpleNamespace(deaths=0)  # which death of his it is (revive.py)
        self.way, self.speed = collections.deque(), 0.0
        self.others = types.SimpleNamespace(body=b"", public={
            **HEALTH, "maxhp": HEALTH["hp"], "maxshield": HEALTH["shield"], "name": name, "uid": 0, "charid": body, "camp": CAMP, "level": 1,
            "Role_roleID": role, "Reliquary_nowReliquaryID": int(role[1:]), "Weapon_usingSlot": "kinetic",
            "Equip_showWeaponItems": {slot: {"weaponID": weapon, "dyeColor": 0} for slot, weapon in WEAPONS.items()},
            "Equip_weaponUid": {slot: f"{weapon}_{slot}" for slot, weapon in WEAPONS.items()},
            "Dress_dressData": {"vehicle": 0, "teleportEffect": 0, "ghost": 6110002, "helmet": 0, "roleDress": 0, "reliquary": 0},
            "Head_faceID": "fh01", "Head_faceCreateData": FACE})

    def behind(self):
        """How much of the way he still has to go, in metres."""
        return sum(math.dist(a, b) for a, b in itertools.pairwise((self.position, *self.way)))

    def walk(self, gap, seconds):
        """On along the way of the player, until only the gap is left."""
        left = self.behind() - gap
        room = max(0.0, min(left, (HURRY if left > FAR else RUN) * seconds))
        self.speed = room / seconds if seconds > 0 else 0.0
        while room > 0 and self.way:
            to = self.way[0]
            away = math.dist(self.position, to)
            if math.dist(self.position[::2], to[::2]) > 0.01:
                self.yaw = math.atan2(to[0] - self.position[0], to[2] - self.position[2])
            if away <= room:
                self.position = self.way.popleft()
                room -= away
            else:
                self.position, room = tuple(a + (b - a) * room / away for a, b in zip(self.position, to)), 0.0

    def put(self, position, yaw):
        self.position, self.yaw, self.speed = tuple(position), yaw, 0.0
        self.way.clear()


class Bots:
    """Those of one mission. In the crew of its host."""
    def __init__(self, session):
        self.session, self.here, self.size = session, [], SIZE
        self.leader, self.last, self.then = None, None, None  # whom they follow, his last place, and when that was
        self.asked = False  # DRGATE_BOTS has had its turn
        self.moves = Moves()  # kept from one mission to the next

    def fill(self, count, size=SIZE):
        """So many bots come, but not more than there are empty places."""
        self.size = size
        names = [one for one in races.BOTS if one[0] not in {bot.avatar["name"] for bot in self.here}]
        for name, role, body, *_ in names[:max(0, min(count, self.empty()))]:
            self.here.append(Bot(name, role, body, *self.beside(len(self.here) + 1)))
            self.session.log(f"bots: {name} comes along")

    def empty(self):
        return self.size - len(self.session.crew.members()) - len(self.here)

    def leave(self):
        """The mission is over, or the host is on his way to another one."""
        self.here, self.leader, self.last, self.then, self.asked = [], None, None, None, False

    def beside(self, number):
        import crew  # it needs this module
        one = self.leader or self.session
        return crew.beside(one.position, one.yaw, len(self.session.crew.members()) + number - 1), one.yaw

    def tick(self, now):
        me = self.session
        if me.crew.host or not getattr(me, "dungeon", None):  # it has none at all until he is in his first place
            return
        if not self.asked and me.arrived and me.settled and me.strikes.gameplay:
            self.asked = True
            self.fill(int(os.environ.get("DRGATE_BOTS") or 0))
        while self.here and self.empty() < 0:  # a player has come: a bot makes room for him
            self.session.log(f"bots: {self.here.pop().avatar['name']} makes room")
        if self.here:
            self.follow(now)

    def follow(self, now):
        """They go after the first one of the team who is on his feet."""
        there = [one for one in self.session.crew.members() if one.arrived and one.settled and one.position]
        leader = next((one for one in there if not one.combat.dead), None)
        seconds, self.then = min(1.0, now - self.then) if self.then is not None else 0.0, now
        if not leader:
            for bot in self.here:
                bot.speed = 0.0
        else:
            spot = tuple(leader.position)
            if leader is not self.leader or self.last is None or math.dist(self.last, spot) > JUMP:
                self.leader, self.last = leader, spot
                self.gather()
            elif leader.landed and math.dist(self.last, spot) >= STEP:
                self.last = spot
                for bot in self.here:
                    bot.way.append(spot)
            for number, bot in enumerate(self.here):
                if bot.behind() > LOST:
                    bot.put(*self.beside(number + 1))
                bot.walk(GAP + APART * number, seconds)
        for number, bot in enumerate(self.here):  # not in step with each other
            bot.others.body = self.moves.body(RUNS if bot.speed > STILL else STANDS, now + number * STRETCH / 3)
        for one in there:
            for bot in self.here:
                if one.others.shown.get(bot.avatar_id) is bot:
                    one.others.place(bot, bot.speed)

    def gather(self):
        """All of them next to the player: at the beginning, and when he has been taken somewhere."""
        for number, bot in enumerate(self.here, 1):
            bot.put(*self.beside(number))
