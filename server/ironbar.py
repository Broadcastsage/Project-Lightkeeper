"""The PvP matches (docs/pvp.md): Iron Bar with two teams and three zones, Clash without zones, and Rumble, everybody against everybody. The rules
are in control.py, what a shot costs is in pvp.py; here is what the clients see of it.

The match runs in the session of the host, as a strike with several players does (crew.py), and the things that all have are the same for all: the data
entity with the score, and the zones. Which side somebody is on is only his own `camp`.

From the client's scripts: DungeonPvpDataEntity (readyTime, startTime, endTime, extraTime, camp2Score, avatarInfo; its Succeed wants allScore, mvp and
avatarInfo), OccupyPointPVP (occupyCamp, changingCamp, statusCode, CProgress, entityIDList) and Dungeon.SyncKillInfo."""
import functools
import itertools
import math
import random
import time

import combat
import contracts
import control
import crew
import elimination
import killfeed
import medley
import missions
import others
import pvp
import pvpbots

IRON_BAR, CLASH, ELIMINATION, RUMBLE = 11, 12, 13, 14  # ActivityRuleData.gameplayType
ZONES = {IRON_BAR: 3, CLASH: 0, ELIMINATION: 1, RUMBLE: 0}  # so many a map of it has
ENTITY = "DungeonPvpDataEntity"
ENTITIES = ENTITY, elimination.ENTITY, *medley.KINDS  # DungeonData.dataEntity
BOTS = ENTITY, elimination.ENTITY, medley.CLONES, medley.TAG, medley.ARSENAL  # those of them that our bots can play
ZONE, BIRTH, DEPOT = "OccupyPointPVP", "RebornPoint", "HeavyBulletDepot"
NEAR = 6.0  # metres to the box of ammunition, with something for the way of the news. Ours
RADIUS, HIGH = 5.0, 4.0  # metres: of a zone. Ours, until the level script says more
READY = 5.0  # seconds before it begins. Ours
SAFE = 25.0  # metres: nobody comes back with an enemy so near, if there is another place. Ours
GONE = 10.0  # seconds until a team wins if nobody is left of the other one. Ours
LEAVE = 30.0  # seconds that the result stays


def rule(gameplay):
    return combat.table("ActivityRuleData").get(str(gameplay), {})


def dungeon(gameplay):
    """A map of the activity, or None if it is not one of these. Which one a match gets: draw."""
    return next(iter(maps(gameplay)), None)


def maps(gameplay):
    """Maps with the right data entity, objectives and starting places."""
    kind = rule(gameplay).get("gameplayType")
    return [place for place in missions.maps(rule(gameplay)) if combat.table("DungeonData").get(str(place), {}).get("dataEntity") in ENTITIES
            and len(zones(place)) == (0 if medley.kind(place) in (medley.TAG, medley.ARSENAL) else ZONES[kind]) and len(ends(place)) == 2] if kind in ZONES else []


def draw(gameplay):
    """The map for a match. The activity says how often each comes."""
    places = maps(gameplay)
    return random.choices(places, [rule(gameplay).get("dungeonQueue", {}).get(str(place), 1) for place in places])[0]


@functools.lru_cache(None)
def zones(place):
    """{key: (level script thing, position)} of a map."""
    return {key: (thing, missions.place(thing)) for key, thing in missions.script(place).items() if thing["Type"] == ZONE and thing["Property"].get("charid") != medley.SPARK and missions.place(thing)}


@functools.lru_cache(None)
def depot(place):
    """(level script thing, position) of the box with heavy ammunition, or None. Meltdown has two in the same place: the first one counts."""
    return next(((thing, missions.place(thing)) for thing in missions.script(place).values() if thing["Type"] == DEPOT and missions.place(thing)), None)


@functools.lru_cache(None)
def births(place):
    """[(position, yaw)] where players appear: of the level script, or of SpaceData."""
    things = missions.script(place)
    found = [(tuple(missions.place(thing)), math.radians(missions.turn(things, thing))) for thing in things.values()
             if thing["Type"] == BIRTH and missions.place(thing)]
    space = combat.table("SpaceData").get(str(combat.table("DungeonData").get(str(place), {}).get("spaceno")), {})
    return found or [(tuple(spot[:3]), spot[3]) for spot in space.get("rebornPos") or space.get("location") or []]


@functools.lru_cache(None)
def ends(place):
    """Where the two teams begin: the level script has one place for each (BornPoint). They look at the middle of the zones, or of the map, which is
    ours: the places have no direction of their own."""
    spots = [missions.place(thing) for thing in missions.script(place).values() if thing["Type"] == missions.BORN][:2]
    goals = [spot for _, spot in zones(place).values()] or spots
    middle = [sum(spot[axis] for spot in goals) / max(1, len(goals)) for axis in range(3)]
    return [(tuple(spot), math.atan2(middle[0] - spot[0], middle[2] - spot[2])) for spot in spots]


def start(place):
    return ends(place)[0]


def birth(place, friends, enemies):
    """Where somebody comes back: near his own people, and far enough from the others."""
    spots = births(place)
    calm = [spot for spot in spots if all(math.dist(spot[0], enemy) > SAFE for enemy in enemies)]
    if not calm:
        return max(spots, key=lambda spot: min(math.dist(spot[0], enemy) for enemy in enemies))
    if not friends:
        return random.choice(calm)
    return min(calm, key=lambda spot: min(math.dist(spot[0], friend) for friend in friends))


def sides(groups, camps):
    """{camp: [...]}: those who came together stay together, and the teams are as big as each other as far as that goes. In a Rumble everybody is on
    his own, also those of a fireteam."""
    if len(camps) != 2:
        return dict(itertools.zip_longest(camps, ([one] for group in groups for one in group), fillvalue=[]))
    everybody = sum(map(len, groups))
    first = min((some for number in range(len(groups) + 1) for some in itertools.combinations(range(len(groups)), number)),
                key=lambda some: abs(everybody - 2 * sum(len(groups[index]) for index in some)))
    return {camps[0]: [one for index in first for one in groups[index]],
            camps[1]: [one for index, group in enumerate(groups) if index not in first for one in group]}


def fits(gameplay, members):
    """Whether they can be two teams, none of them too big, without taking a fireteam apart. Not so with three groups of four, for instance."""
    if rule(gameplay)["teamNum"] != 2:
        return len(members) <= rule(gameplay)["teamNum"] * rule(gameplay)["maxTeamAvatarNum"]
    return max(map(len, sides(together(members), (1, 2)).values())) <= rule(gameplay)["maxTeamAvatarNum"]


def bots(gameplay):
    """How many bots a match can have, with everybody in it, if the live game had them there."""
    places = maps(gameplay)
    if not rule(gameplay).get("enableAI") or not places or any(medley.kind(place) not in BOTS for place in places):
        return 0
    return rule(gameplay)["teamNum"] * rule(gameplay)["maxTeamAvatarNum"]


def opponents(gameplay, members):
    """Whether there is somebody to play against."""
    return len(members if rule(gameplay).get("teamNum") != 2 else together(members)) > 1


def together(members):
    """The fireteams among them, and everybody else alone."""
    groups, left = [], list(members)
    while left:
        mates = left[0].strikes.fireteam.mates()
        group = [one for one in left if one is left[0] or one in mates]
        groups.append(group)
        left = [one for one in left if one not in group]
    return groups


def roleid(session):
    return str(session.avatar.get("roleid"))


class Bar:
    """The part of a session in it: the match, if it is the host of one."""
    box = None

    def __init__(self, session):
        self.session, self.match = session, None
        self.fresh = True  # he has just logged in

    def leave(self):
        if self.match and self.match.rules:
            self.match.rules.left(())
        self.match = None

    def open(self):
        """Whether somebody can still come into the match (Strikes.open asks for joinAfterStart, too)."""
        return bool(self.match and not self.match.over)

    def welcome(self, one):
        """He has loaded. Who was the host then may have passed on the match."""
        if match := one.crew.lead.strikes.ironbar.match:
            match.welcome(one)
        else:
            one.strikes.exit()

    @property
    def kept(self):
        """The match goes on for a while without anybody: who has lost the connection can come back (`back`)."""
        return bool(self.match and not self.match.over and self.match.seats)

    def give_up(self):
        """He leaves by the door: his place is not kept."""
        if match := self.session.crew.lead.strikes.ironbar.match:
            match.seats.pop(roleid(self.session), None)

    def back(self):
        """He has logged in again after he had lost the connection, or his game had crashed: his match still runs, and he goes into it."""
        me = self.session
        if not self.fresh or not me.settled:
            return
        self.fresh = False
        for one in [*getattr(me.proto, "sessions", {}).values()] if not me.dungeon else ():
            bar = one.strikes.ironbar
            if one is not me and bar.kept and roleid(me) in bar.match.seats:
                me.log("iron bar: back into his match")
                one.strikes.bring(me)
                return

    def heir(self):
        """Who goes on with the match if this player leaves it: he is its host, and somebody else is there. Also before it has begun, and while the
        result is on the screen."""
        me, now = self.session, time.monotonic()
        if me.crew.host or me.crew.empty or not me.crew.guests or not (self.match or medley.kind(me.dungeon) in ENTITIES):  # without guests first: before his first place he has no dungeon
            return None
        return next((one for one in me.crew.here() if one.settled and now - one.last_seen < others.SILENT), None)

    def pass_on(self, new):
        """new: the Bar of somebody else."""
        new.match, self.match = self.match, None
        if new.match:
            new.match.session = new.session
            if new.match.depot:
                new.match.depot.session = new.session

    def run(self):
        return {"readyTime": 0.0, "startTime": 0.0, "endTime": 0.0, "extraTime": 0, "camp2Score": {},
                **({"curRound": 0, "bornLimit": True} if elimination.plays(self.session.dungeon) else {})}

    def begin(self, data):
        self.match = Match(self.session, data, self.session.strikes.gameplay)

    def tick(self, now):
        if self.match:
            self.match.tick(now)

    def extra(self):
        return ()


class Depot:
    """The box with heavy ammunition. Its times are in the level script: when it is there for the first time (firstChangeSpeed), how long it takes the
    next time (changeSpeed), and how long the others can still have some after the first one did (availableInterval). Everybody once."""
    def __init__(self, session, thing, spot):
        self.session, self.spot, self.had = session, spot, []
        own = thing["Property"]
        self.first, self.again, self.shared = own.get("firstChangeSpeed", 60.0), own.get("changeSpeed", 120.0), own.get("availableInterval") or 0.0
        self.since, self.until = time.time() + self.first, None  # there from then on; until: when it goes, once somebody has had some
        self.eid = session.create_in_space(DEPOT, {**contracts.empty(own), "charid": own.get("charid", ""), "entityKey": thing.get("EntityID", ""),
                                                   "rotation": own.get("rotation", [0.0, 0.0, 0.0]), "changeSpeed": self.again, "firstChangeSpeed": self.first,
                                                   "availableInterval": self.shared, "availableTime": self.since, "availableLastTime": 0.0,
                                                   "pickedAvatarID": [], "createTime": time.time()}, spot)

    def take(self, one):
        now = time.time()
        if now < self.since or one in self.had or one.combat.dead or not one.position or math.dist(one.position, self.spot) > NEAR:
            return
        self.had.append(one)
        one.more_ammo(pvp.HEAVY)
        self.session.list_append(self.eid, "pickedAvatarID", one.avatar_id.decode())
        if self.until is None:
            self.until = now + self.shared
            self.session.set_props(self.eid, {"availableLastTime": self.until})

    def tick(self):
        if self.until is None or time.time() < self.until:
            return
        self.since, self.until = time.time() + self.again, None
        while self.had:
            self.had.pop()
            self.session.list_pop(self.eid, "pickedAvatarID", len(self.had))
        self.session.set_props(self.eid, {"availableLastTime": 0.0, "availableTime": self.since})


class Handlers:
    """The client's calls about the things of a match, for GateSession."""
    def cs_AchieveHeavyBullet(self, eid, *rest):
        match = (self.crew.host or self).strikes.ironbar.match
        if match and match.depot and eid == match.depot.eid and not match.over and self.others.pvp.camp is not None:
            match.depot.take(self)


class Match:
    """That of the host. team: {camp: [sessions]}."""
    def __init__(self, session, data, gameplay):
        self.session, self.data, self.gameplay, self.place = session, data, gameplay, session.dungeon
        numbers = combat.table("DungeonData").get(str(self.place), {})
        self.numbers = numbers.get("defaultParam", {})
        self.seconds = float(numbers.get("stdFinishTime", 300))
        self.camps = rule(gameplay).get("teamCamp") or [101, 102]
        self.team, self.count, self.game, self.points = {camp: [] for camp in self.camps}, {}, None, {}
        self.feed, self.depot = killfeed.Feed(), None
        self.rules = medley.rules(self)
        self.down, self.ups = {}, {}  # who is down, as the icons show it, and how often he has got up again
        self.seats = {}  # whose place is kept if he loses the connection: {role id: (his session, his team)}
        self.rounds = elimination.plays(self.place)  # who falls stays down until somebody helps him, or the round is over
        if self.rounds:
            self.seconds = float(self.numbers.get("roundTime", 90))
        self.over, self.alone = False, None  # alone: since when only one of the teams is there
        self.squad = pvpbots.Squad(self, session.crew.bots.wanted if bots(gameplay) else 0)
        if self.squad.here:
            session.crew.bots.mind, session.crew.bots.here = self.squad, self.squad.here
        self.team.update({camp: [*those] for camp, those in sides(together(session.crew.members()), self.camps).items()})
        for bot in self.squad.here:  # the real players are against each other, as far as their fireteams allow it, and bots fill up
            min(self.team.values(), key=len).append(bot)
        for camp, spot in zip(self.camps, self.beginnings()):
            for number, one in enumerate(self.team[camp]):
                self.count[one] = {"kill": 0, "dead": 0, "assist": 0}
                if one not in self.squad.here:
                    self.seats[roleid(one)] = one, camp
                one.others.pvp.enter(camp, self.killed, self.birth, self.feed.hurt)
                one.others.pvp.over, one.others.pvp.stays = True, self.rounds  # until it begins
                if one.ammo:
                    one.arm()  # he has other ammunition now
                one.back = spot
                one.teleport(crew.beside(*spot, number), spot[1])
        wait = medley.film(self.place) if self.rules else READY
        self.begins = time.monotonic() + wait
        self.tell(readyTime=time.time() + wait, camp2Score=dict.fromkeys(self.camps, 0), avatarInfo=self.people())

    def place_for(self, one):
        """The team of somebody who comes later: that of his fireteam, else the one with the fewest players. A bot makes room. None: there is no room."""
        _, seat = self.seats.get(roleid(one), (None, None))
        real = {camp: [other for other in self.session.crew.members() if other is not one and self.side(other) == camp] for camp in self.camps}
        free = [camp for camp in self.camps if len(real[camp]) < rule(self.gameplay)["maxTeamAvatarNum"]]
        mates = one.strikes.fireteam.mates()
        return min(free, key=lambda camp: (camp != seat, not any(mate in real[camp] for mate in mates), len(real[camp])), default=None)

    def welcome(self, one):
        """Somebody comes into the match after its beginning, or comes back: then he still has his numbers."""
        camp = self.place_for(one)
        if self.over or camp is None:
            one.strikes.exit()
            return
        bots = [bot for bot in self.squad.here if self.side(bot) == camp]
        if bots and sum(self.side(other) == camp for other in self.everybody()) >= rule(self.gameplay)["maxTeamAvatarNum"]:
            self.dismiss(bots[-1])
        old, _ = self.seats.get(roleid(one), (one, camp))
        if old is not one and old in self.count:  # he has logged in again
            self.count[one] = self.count.pop(old)
            self.team = {camp: [other for other in team if other is not old] for camp, team in self.team.items()}
            self.session.set_attr(self.data, ["avatarInfo", old.avatar_id.decode()], None)
        self.seats[roleid(one)] = one, camp
        self.count.setdefault(one, {"kill": 0, "dead": 0, "assist": 0})
        self.team[camp] = [other for other in self.team[camp] if other is not one] + [one]
        one.others.pvp.enter(camp, self.killed, self.birth, self.feed.hurt)
        one.others.pvp.over, one.others.pvp.stays = self.game is None or self.rounds and self.game.again is not None, self.rounds  # until it begins
        if one.ammo:
            one.arm()
        if self.rules and self.game:
            self.rules.joined(one)
        one.back = self.birth(one)
        one.teleport(*one.back)
        if self.rounds and self.game and self.game.again is None:
            one.combat.fall(*one.back)  # not back on his feet by logging in again: a teammate helps him up, or the next round begins. Ours
        self.session.set_attr(self.data, ["avatarInfo", one.avatar_id.decode()], self.person(one))
        self.session.log(f"iron bar: {one.avatar.get('name')} comes into it, camp {camp}")

    def dismiss(self, bot):
        """A bot makes room for a player."""
        self.squad.here.remove(bot)
        self.count.pop(bot, None)
        for team in self.team.values():
            if bot in team:
                team.remove(bot)
        if self.rules:
            self.rules.left(self.everybody())
        self.session.set_attr(self.data, ["avatarInfo", bot.avatar_id.decode()], None)
        self.session.log(f"iron bar: {bot.avatar['name']} makes room")

    def beginnings(self):
        """For two teams the level script says it. In a Rumble the places to come back are for the beginning, too (ours), far from each other."""
        if len(self.camps) == 2:
            return ends(self.place)
        spots, found = births(self.place), []
        while len(found) < min(len(self.camps), len(spots)):
            found.append(max((spot for spot in spots if spot not in found), key=lambda spot: min((math.dist(spot[0], one[0]) for one in found), default=0)))
        return found

    def tell(self, **props):
        self.session.set_props(self.data, props)

    def side(self, one):
        return one.others.pvp.camp

    def everybody(self):
        """Those who have not left, also who has lost the connection and may come back."""
        return [one for one in (*self.session.crew.members(), *self.squad.here) if one in self.count and self.side(one) is not None]

    def here(self):
        """Those who play now."""
        now = time.monotonic()
        return [one for one in self.everybody() if now - one.last_seen < (others.SILENT if one.arrived else crew.LOADS)]

    def people(self):
        return {one.avatar_id.decode(): self.person(one) for one in self.everybody()}

    def person(self, one, **more):
        count = self.count[one]
        # The row of icons in Elimination (PVPPlayerMainSkillInfo.RefreshIconState): whose it is, his relic, whether he is there and on his feet
        icon = {"id": one.avatar_id.decode(), "reliquary": int(one.characters.role[1:]), "inSpace": True, "isDead": bool(one.combat.dead), "inSuperPower": False}
        self.down[one] = icon["isDead"]
        return one.strikes.player(**icon, camp=self.side(one), killNum=count["kill"], deadNum=count["dead"], assistNum=count["assist"], score=float(count["kill"]), **more)

    def begin(self):
        now = time.monotonic()
        if self.rounds:
            self.game = elimination.Rounds(self, self.camps, zones(self.place), now, self.numbers)
        else:
            self.game = control.Control(self.camps, zones(self.place), now, self.numbers.get("winScore", 100), self.seconds,
                                        self.numbers.get("extraTimeLimit", 0))
        for name, (key, (thing, spot)) in zip("ABC", zones(self.place).items()):  # the letters are for the line under the score
            self.points[key] = self.session.create_in_space(ZONE, {
                "name": name,
                "belongEtsName": thing.get("script", ""), "entityKey": key, "instanceID": key, "createTime": time.time(), "Status_state": 0,
                **contracts.empty(thing["Property"]), "occupyCamp": 0, "changingCamp": 0, "statusCode": control.NONE, "entityIDList": [],
                "CProgress_point": 0.0, "CProgress_rate": 0.0, "CProgress_refreshTime": time.time()}, spot)
        if box := depot(self.place):
            self.depot = Depot(self.session, *box)
        for one in self.everybody():
            one.others.pvp.over = False
        self.shown = {key: {} for key in self.points}
        self.inside = {key: [] for key in self.points}
        if self.rules:
            self.rules.begin()
        self.tell(startTime=time.time(), endTime=time.time() + self.seconds, isDungeonStart=1, **({"curRound": 1} if self.rounds else {}))

    def tick(self, now):
        if self.over:
            return
        if self.game is None:
            if now >= self.begins:
                self.begin()
            return
        if self.depot:
            self.depot.tick()
        for one in self.here():
            if one.combat.dead:
                self.feed.died(one)  # by a fall, too
                if self.rules:
                    self.rules.died(one)
        if self.rounds:
            self.icons()
        there, before, longer = {}, dict(self.game.points), self.game.longer
        if self.rules:
            self.rules.left(self.everybody())
            self.rules.tick(now)
        for key, (_, spot) in zones(self.place).items():
            those = [one for one in self.here() if one.arrived and one.position and not one.combat.dead
                     and math.dist(one.position[::2], spot[::2]) < RADIUS and abs(one.position[1] - spot[1]) < HIGH]
            self.among(key, those)
            there[key] = {camp: sum(self.side(one) == camp for one in those) for camp in self.camps}
        for key, camp in self.game.tick(now, there):
            for one in self.inside[key] if self.rules else ():
                if self.side(one) == camp:
                    self.rules.captured(one)
        left = {self.side(one) for one in self.here()}
        self.alone = (self.alone or now) if len(left) == 1 else None
        if self.alone and now >= self.alone + GONE:  # the client sees from the points who has won
            self.game.points[left.pop()], self.game.over = self.game.wins, True
        for key in self.points:
            self.show(key)
        if self.game.longer and not longer:
            self.tell(extraTime=int(self.game.extra), endTime=time.time() + self.game.extra)
        self.scored(before)

    def icons(self):
        """Who is down now, and who is up again. The client also says from it who is the last one of a team (PVPMainUIBase._LastPlayerInfo)."""
        for one in self.everybody():
            if self.down.get(one) != (dead := bool(one.combat.dead)):
                self.down[one] = dead
                path = ["avatarInfo", one.avatar_id.decode()]
                self.session.set_attr(self.data, [*path, "isDead"], dead)
                if dead and not self.ups.get(one):  # the client plays the skull with this one, but only once. After that the place would be empty
                    self.session.set_attr(self.data, [*path, "deadNum"], self.count[one]["dead"])
                elif not dead:  # and with this one it goes again
                    self.ups[one] = self.ups.get(one, 0) + 1
                    self.session.set_attr(self.data, [*path, "reviveCount"], self.ups[one])

    def scored(self, before):
        if before != self.game.points:
            for camp, points in self.game.points.items():  # the client shows the score when one entry changes, not when all are replaced
                if points != before.get(camp):
                    self.session.set_attr(self.data, ["camp2Score", camp], points)
        if self.game.over and not self.over:
            self.finish()

    def among(self, key, those):
        listed = self.inside[key]
        for one in [one for one in listed if one not in those]:
            self.session.list_pop(self.points[key], "entityIDList", listed.index(one))
            listed.remove(one)
        for one in those:
            if one not in listed:
                self.session.list_append(self.points[key], "entityIDList", one.avatar_id.decode())
                listed.append(one)

    def show(self, key):
        """What has changed about a zone. How full it is goes out twice a second at most."""
        zone, known, now = self.game.zones[key], self.shown[key], time.monotonic()
        props = {"occupyCamp": zone.owner, "changingCamp": zone.taker, "statusCode": zone.status}
        news = {name: value for name, value in props.items() if known.get(name) != value}
        point = round(100.0 * zone.done, 1)
        if point != known.get("CProgress_point") and (news or now > known.get("at", 0.0) + 0.5):
            news.update(CProgress_point=point, CProgress_refreshTime=time.time())
            known["at"] = now
        if news:
            known.update(news)
            self.session.set_props(self.points[key], news)

    def birth(self, who):
        """Where he comes back."""
        enemies = [one.position for one in self.here() if self.side(one) != self.side(who) and one.position]
        friends = [one.position for one in self.here() if self.side(one) == self.side(who) and one is not who and not one.combat.dead]
        return birth(self.place, friends, enemies)

    def killed(self, who, by, weapon, weak, skill=None):
        """pvp.py: one of them has shot another one."""
        self.count[who]["dead"] += 1
        self.count[by]["kill"] += 1
        special, helpers, revenge, row = self.feed.killed(who, by)
        news = {"killerInfo": self.card(by), "killedInfo": self.card(who), "weaponID": weapon, "weakPart": weak, "killNum": 1,
                "position": [*map(float, who.position or (0.0, 0.0, 0.0))],  # where a mate has died is shown (PVPMainUI._ShowTeammateDeadUI)
                **({"skillID": skill} if skill else {})}
        for one in self.everybody():
            one.entity_call("Dungeon.SyncKillInfo", news, eid=one.avatar_id)
        if self.game and not self.over:
            before = dict(self.game.points)
            self.game.killed(self.side(by))
            if self.rules and (more := self.rules.killed(who, by)):
                self.game.score(self.side(by), more)
            mine = {**news, **special, "killerID": by.avatar_id.decode(), "point": self.game.points[self.side(by)] - before[self.side(by)]}
            by.entity_call("Dungeon.SyncMyKillInfo", mine, eid=by.avatar_id)
            if revenge:
                by.entity_call("Dungeon.SyncRevengeInfo", {"beRevengeInfo": self.card(who), "killerID": mine["killerID"]}, eid=by.avatar_id)
            for one in helpers:
                if one in self.count:
                    self.count[one]["assist"] += 1
                    one.entity_call("Dungeon.SyncMyKillInfo", {**news, "killerID": mine["killerID"], "point": 0}, eid=one.avatar_id)
            if row >= killfeed.STREAK:
                for one in self.everybody():
                    one.entity_call("Dungeon.SyncKeepKillInfo", {"killedInfo": self.card(by), "killNum": row}, eid=one.avatar_id)  # the client's name for him
            self.scored(before)

    def arms(self, one):
        """His weapons. The one of the first slot is in the hands of the figure in the result (ResultUtil.GetAvatarModelData), which does not come
        without it."""
        return {uid: {**one.weapons.get(uid, {}), "weaponID": weapon} for uid, weapon, *_ in one.ammo.values()}

    def card(self, one):
        return {"id": one.avatar_id.decode(), "name": one.avatar.get("name", ""), "camp": self.side(one), "level": one.avatar.get("teamLevel", 1)}

    def prize(self, one):
        """Only the modes that were open on the live servers have any (GameplayRewardData). The board after the result lists what it was."""
        ways = combat.table("GameplayRewardData").get(str(self.gameplay), {}).get("Normal", {})
        winner = self.game.winner
        if reward := ways.get("tie" if winner is None else "win" if winner == self.side(one) else "lose", {}).get("rewardID"):
            one.rewards.won(self.gameplay, reward)

    def finish(self):
        self.over = True
        winner, people = self.game.winner, self.everybody()
        best = {}  # one of each team, and each team sees its own (DungeonPvpDataEntity.ShowMVPResult)
        for one in sorted(people, key=lambda one: (self.count[one]["kill"], -self.count[one]["dead"])):
            best[self.side(one)] = one.avatar_id.decode()
        self.session.log(f"iron bar: {self.game.points}, won by {winner}")
        info = {one.avatar_id.decode(): self.person(one, isRobot=one in self.squad.here, weapons=self.arms(one), bondData={}, curRankTitle={}, entryTypeDict={},
                                                    roleSettleEmoteSlots=one.wardrobe.result_emotes(one.characters.role)) for one in people}
        for one in people:
            if self.rules:
                self.rules.clear(one)
            if one not in self.squad.here:
                self.prize(one)
            one.entity_call("Dungeon.Succeed", {
                "mvp": [*best.values()], "isSucceed": True, "gameplayID": self.gameplay, "logicEndTime": time.time(), "finishTime": time.time(), "totalTime": self.seconds,
                "leaveTime": LEAVE, "delayResultUI": 0, "hightRewrad": False, "taskFlag": False, "recordResultData": {},
                "allScore": dict(self.game.points), "winnerCamp": winner or 0, "avatarInfo": info}, eid=one.avatar_id)
            one.strikes.ended()
            one.strikes.over = one.others.pvp.over = True
        self.tell(isFinish=1)
        if self.squad.here:
            pvpbots.keep(self.place, self.squad.ground)
