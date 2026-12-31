"""Bots in a PvP match (docs/bots.md): they fill the empty places of Control, Clash, Rumble, Tag-Team Rumble and The Clone Warriors.

They are bots as in a strike (bots.py): how they look, move their bodies and show a shot. But each plays for his own team: he goes to a zone that is not
theirs, or to an opponent, shoots at whom he meets, falls, and comes back where the match says. All of it is decided here, ten times a second, in the
session of the host. How they play is ours: the live behaviours were on the server.

The server knows no walls. A bot walks where a player of the match has walked before, if that leads there, and straight on if not. He shoots at an opponent
who is near, or farther away if somebody has walked straight from one to the other: then there is no wall."""
import collections
import functools
import heapq
import json
import math
import os
import random
import time
import types

import bots
import characters
import combat
import gate
import ground
import lasting
import medley
import missions
import pvp

RUN = 5.5  # metres per second
SEES, FEELS = 35.0, 12.0  # metres: whom he shoots at; so near also if nobody has walked there yet
HITS, ALONE = 0.25, 0.45  # the share of his shots that hit, and where everybody is on his own: there nobody helps him
SHOTS, REST = (3, 7), (0.9, 2.0)  # as in bots.py
WAKES = (0.3, 0.9)  # seconds until he shoots at somebody whom he has just seen
BACK = 5.0  # seconds until he comes back
AGAIN = (6.0, 12.0)  # seconds until he thinks about where to go
CROWD = 20.0  # metres that a zone seems farther away for each one of his team who is on his way there
WIDE = 3.0  # metres around the middle of a zone where they stand
CLOSE = 1.0  # metres: he is there
HELPS = 2.0  # metres: so near he can help a teammate up (elimination.py)
STAND = {"RebornPoint", "BornPoint", "OccupyPointPVP", "HeavyBulletDepot", "PVPWeaponStation"}  # things of a level script that stand on the ground
DODGE, READY = (2.0, 4.5), 0.35  # metres to the side between two bursts, and so many seconds before the next one he has turned back (ours)
TURNS = 90, 60, 120, 30, 150, 0, 180  # degrees from the way to his opponent, in the order in which he tries them
APART = 1.8  # metres between two who shoot; they step aside until then
LEVEL, NEAR = 0.6, 2.5  # metres up or down, and to the side, for a height that is right
LINKS = 3  # so many ways go from each of these places to the nearest others
MORE = [("[Bot]" + name, *look) for name, look in zip(("Juno", "Calder", "Wren", "Bastian", "Odile", "Fintan", "Mireille", "Sorrel"),
                                                      (("h308", "a803"), ("h102", "a203")) * 4)]


def names(count):
    return (bots.names(99) + MORE)[:count]


def spots(place):
    """Places of a map where one can stand: what its level scripts have there, also those of the other modes on the same map."""
    space = combat.table("DungeonData").get(str(place), {}).get("spaceno")
    found = set()
    for other, data in combat.table("DungeonData").items():
        if space and data.get("spaceno") == space:
            things = missions.script(int(other)) or {}
            found |= {tuple(missions.place(thing)) for thing in things.values() if thing["Type"] in STAND and missions.place(thing)}
    return sorted(found)


@functools.lru_cache(None)
def net(place):
    """{spot: [(metres, spot)]}: from each to the nearest ones, and so far that one gets everywhere. Whether there is a wall in between is not known."""
    return mesh(spots(place))


def mesh(those):
    links = collections.defaultdict(dict)
    for one in those:
        near = sorted((steep(one, other), other) for other in those if other != one)
        for far, other in near[:LINKS]:
            links[one][other] = links[other][one] = far
    while True:  # two parts without a way between them get the shortest one there is
        part, open_ = set(), those[:1]
        while open_:
            one = open_.pop()
            part.add(one)
            open_ += [other for other in links[one] if other not in part]
        rest = [one for one in those if one not in part]
        if not rest:
            return {one: [(far, other) for other, far in links[one].items()] for one in those}
        far, one, other = min((steep(one, other), one, other) for one in part for other in rest)
        links[one][other] = links[other][one] = far


def steep(a, b):
    """Metres from one to the other; up and down count more, as there are stairs somewhere else."""
    return math.dist(a, b) + 2.0 * abs(a[1] - b[1])


def along(place, a, b):
    """The spots on the way from a to b, and b."""
    return through(net(place), a, b)


def through(links, a, b):
    if not links:
        return [tuple(b)]
    start, end = (min(links, key=lambda spot: steep(spot, at)) for at in (a, b))
    cost, came, open_ = {start: 0.0}, {start: None}, [(0.0, start)]
    while open_:
        far, here = heapq.heappop(open_)
        if here == end:
            break
        for more, other in links[here] if far <= cost[here] else ():
            if far + more < cost.get(other, math.inf):
                cost[other], came[other] = far + more, here
                heapq.heappush(open_, (far + more, other))
    way = [end]
    while came[way[-1]]:
        way.append(came[way[-1]])
    way.reverse()
    if len(way) > 1 and math.dist(a, way[1]) < math.dist(way[0], way[1]):  # not back first
        way.pop(0)
    return [*way, tuple(b)] if steep(a, b) > steep(a, way[0]) else [tuple(b)]


class Overshield:
    """What overshield.Overshield is for a player. Nobody but he himself would see it."""
    def __init__(self, bot):
        self.bot, self.left, self.until = bot, 0.0, 0.0

    @property
    def now(self):
        return self.left if time.monotonic() < self.until else 0.0

    def share(self, share, seconds):
        if not self.bot.combat.dead:
            self.left, self.until = share * sum(self.bot.combat.full.values()), time.monotonic() + seconds

    def catch(self, damage):
        caught = min(self.now, damage)
        self.left -= caught
        return damage - caught

    def clear(self):
        self.left = 0.0


class Traits:
    """What the modes ask of a player's Traits: that he is faster for a while."""
    def __init__(self):
        self.favors = {}

    def favor(self, what, seconds, **gives):
        self.favors[what] = [time.monotonic() + seconds, gives]

    @property
    def pace(self):
        return 1 + sum(gives.get("pace", 0.0) for until, gives in self.favors.values() if until > time.monotonic())


class Side:
    """What Pvp is for a player, as far as others ask for it."""
    def __init__(self, bot):
        self.bot, self.camp, self.over, self.told, self.stays = bot, None, False, (), False
        self.ails = lasting.Ailments(bot)

    def enter(self, camp, killed=None, birth=None, hurts=None):
        self.camp, self.told, self.over = camp, (killed, hurts), False
        self.bot.others.public["camp"] = camp

    def hurt(self, by, amount, weapon, weak, skill=None, lasts=False):
        """Somebody of the other team has hit him. As Pvp.hurt."""
        body, now, (killed, hurts) = self.bot.combat, time.monotonic(), self.told or (None, None)
        if self.over or body.dead or now < body.hurt or self.camp is None:
            return False
        if hurts:
            hurts(self.bot, by)
        amount = self.bot.overshield.catch(amount * combat.SHIELD_RATE) / combat.SHIELD_RATE
        if amount <= 0:
            body.hurt = now
            return True
        body.lose(amount, by.avatar_id.decode(), now)
        if body.dead and killed:
            killed(self.bot, by, weapon, weak, skill)
        return True


class Fighter(bots.Bot):
    """One of them. He has what ironbar.Match asks of a session."""
    sleeps = BACK
    force = 1.0  # what his hits are multiplied with

    def __init__(self, host, name, role, body):
        super().__init__(host, name, role, body, host.position, 0.0)
        hp, shield = pvp.bare()
        self.combat.full = {"hp": hp, "shield": shield}
        self.combat.life = dict(self.combat.full)
        self.others.public.update(self.combat.full, maxhp=hp, maxshield=shield)
        self.others.pvp = Side(self)
        self.ammo = {"kinetic": (bots.WEAPONS["kinetic"], bots.WEAPONS["kinetic"])}
        self.weapons, self.back = {}, None
        self.characters = types.SimpleNamespace(role=role, lend=self.become)
        self.overshield, self.traits = Overshield(self), Traits()
        self.abilities = types.SimpleNamespace(faster=lambda share: None)  # he uses none
        self.wardrobe = types.SimpleNamespace(result_emotes=lambda role: {})
        self.strikes = types.SimpleNamespace(deaths=0, over=False, player=self.card, ended=lambda: None)
        self.goal, self.spot, self.thinks = None, None, 0.0  # the zone he goes to (its key), or none; the very place; when he thinks again
        self.route = []
        self.dodged, self.to = -9.0, None  # the shot after which he last ran aside, and where to

    @property
    def last_seen(self):
        return time.monotonic()

    def arm(self):
        """His ammunition is not counted."""

    def more_ammo(self, *args):
        """The same."""

    def set_attr(self, *args):
        """He has no client."""

    def wield(self, weapon):
        """He shoots with this one from now on, and all see it in his hands."""
        import prologue  # it has this module
        self.gun, skill = weapon, combat.table("WeaponData")[weapon]["weaponSkillLiteID"]
        self.ammo = {"kinetic": (weapon, weapon)}
        item, uid = {"weaponID": weapon, "dyeColor": 0}, weapon + "_kinetic"
        skills = {"SkillLite_skillData": {skill: {"skillID": skill, "enable": True, "button": 0, "servercid": 0, "cid": 0, "args": {}}}}
        self.others.public.update({"Equip_showWeaponItems": {"kinetic": item}, "Equip_weaponUid": {"kinetic": uid}, **skills})
        for one in self.seen_by():
            one.set_props(self.avatar_id, skills)
            # Field by field, as for a player: only then the client changes what is in his hands (EquipComponent.OnEquipDataReset)
            one.set_attr(self.avatar_id, ["Equip_showWeaponItems", "kinetic"], item, gate.PROP_AMAP)
            one.set_attr(self.avatar_id, ["Equip_weaponUid", "kinetic"], uid)
            one.entity_call("State.HandleFromRPC", prologue.STATE_SWITCH, {"slot": "kinetic", "withAction": True, "sync": True, "weaponID": weapon},
                            eid=self.avatar_id)

    def become(self, role):
        """He is somebody else from now on. As Characters.looks."""
        data = characters.everybody().get(role)
        if not data or role == self.characters.role:
            return
        self.characters.role = role
        looks = {"Role_roleID": role, "Reliquary_nowReliquaryID": int(role[1:]), "charid": data["charid"], "bodyType": data.get("bodyType", 0)}
        self.others.public.update(looks)
        for one in self.seen_by():
            one.set_props(self.avatar_id, looks)

    def card(self, **more):
        """As Strikes.player."""
        return {"uid": 0, "name": self.avatar["name"], "roleID": self.characters.role, "guildId": "", "guildBriefName": "", "assistNum": 0, "plaqueID": 0,
                "talentNum": 1, "roleDressID": 0, "stickersData": {}, "skinColor": {}, "reliquaryDressID": 0, **more}


def file(place):
    return os.path.join(os.path.dirname(os.path.abspath(gate.DB.path)), "walked", f"{place}.json")


def known(place):
    """Where players have walked on this map in earlier matches (runtime/walked, only on this computer)."""
    found = ground.Ground()
    try:
        with open(file(place), encoding="utf-8") as f:
            found.heights.update({(int(x), int(z)): float(y) for x, z, y in json.load(f)})
    except (OSError, ValueError, TypeError):
        pass  # nobody yet
    return found


def keep(place, what):
    if not what.heights:
        return
    path = file(place)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".new", "w", encoding="utf-8") as f:
        json.dump([[x, z, round(y, 2)] for (x, z), y in what.heights.items()], f)
    os.replace(path + ".new", path)


class Squad:
    """All bots of a match. In Crew.bots of the host as `mind`, so that the others see them (others.py)."""
    def __init__(self, match, count):
        self.match, self.then, self.ground = match, None, known(match.place)
        self.trod = ground.Ground()  # where the bots themselves have been in this match: not as sure, so it is not kept
        self.here = [Fighter(match.session, *one) for one in names(count)]
        self.trail = {}  # where each player was
        for bot in self.here:
            bot.become(medley.hero(match.place))

    def tick(self, now):
        seconds, self.then = min(1.0, now - self.then) if self.then is not None else 0.0, now
        players = [one for one in self.match.session.crew.members() if one.arrived and one.settled and one.position]
        self.learn(players)
        on = self.match.game is not None and not self.match.over
        for number, bot in enumerate(self.here):
            bot.others.pvp.ails.tick(now)
            bot.combat.tick(now, seconds)
            if bot.combat.dead:
                if on and not self.match.rounds and now >= bot.combat.rises and not bot.others.revive.by:
                    self.rise(bot)
                continue
            bot.speed = 0.0
            if on:
                if self.firm(bot):
                    self.fight(bot, now)
                    if bot.whom:
                        self.aside(bot, number, seconds)
                else:
                    bot.whom, bot.shots = None, 0  # first to where he does not stand in the air
                if not bot.whom:
                    self.go(bot, now, seconds)
            self.pose(bot, number, now)
        for one in players:
            for bot in self.here:
                if one.others.shown.get(bot.avatar_id) is bot and not bot.combat.dead:
                    one.others.place(bot, bot.speed)

    def learn(self, players):
        """Where a player has walked, one can walk."""
        for one in players:
            last = self.trail.get(one)
            if one.landed and not one.combat.dead:
                if last and 0.5 < math.dist(last, one.position) < 3.0:  # more is a teleport
                    self.ground.learn(last, one.position, 1)
                if not last or math.dist(last, one.position) > 0.5:
                    self.trail[one] = tuple(one.position)
            else:
                self.trail.pop(one, None)

    def gather(self):
        """A new round (elimination.py)."""
        for bot in self.here:
            bot.goal, bot.route, bot.thinks, bot.whom = None, [], 0.0, None

    def rise(self, bot):
        bot.put(*self.match.birth(bot))
        bot.goal, bot.route, bot.thinks, bot.whom = None, [], 0.0, None
        bot.combat.stand_up(bot.yaw)

    def pose(self, bot, number, now):
        if bot.speed > bots.STILL:
            bot.stepped = now
        doing = bots.RUNS if now - bot.stepped < bots.PACE else bots.AIMS if bot.shots or now - bot.fired < bots.LOWERS else bots.STANDS
        bot.others.body = self.voice.moves.body(doing, now + number * bots.STRETCH / 3)

    # ---- where he goes ----
    def opponents(self, bot):
        return [one for one in self.match.here() if self.match.side(one) != bot.others.pvp.camp and one.arrived and one.position and not one.combat.dead]

    def think(self, bot, now):
        """The nearest zone that is not theirs, but not all to the same one. If they have all of them, or there are none: to an opponent."""
        import ironbar  # it has this module
        bot.thinks, rounds = now + random.uniform(*AGAIN), self.match.rounds and self.match.game
        zones = ironbar.zones(self.match.place) if self.match.game.zones and (not rounds or rounds.longer) else {}
        wanted = {key: spot for key, (_, spot) in zones.items() if self.match.game.zones[key].owner != bot.others.pvp.camp}
        if rounds and bot in rounds.goes:  # to a teammate who is down
            bot.goal, spot = None, rounds.goes[bot].combat.ghost
            if math.dist(bot.position, spot) < HELPS:
                bot.spot, bot.route = spot, []
                return
        elif wanted:
            def far(key):
                mates = sum(one.goal == key for one in self.here if one is not bot and not one.combat.dead and one.others.pvp.camp == bot.others.pvp.camp)
                return math.dist(bot.position, wanted[key]) + CROWD * mates
            goal = min(wanted, key=far)
            if goal == bot.goal:
                return
            turn, out = random.uniform(0, math.tau), random.uniform(0, WIDE)
            x, y, z = wanted[goal]
            bot.goal, spot = goal, (x + math.sin(turn) * out, y, z + math.cos(turn) * out)
        else:
            sparks = [spot for _, spot in getattr(self.match.rules, "sparks", {}).values()]  # of Tag-Team Rumble
            those = sparks + [one.position for one in self.opponents(bot)]
            if not those:
                return
            bot.goal, spot = None, tuple(min(those, key=lambda spot: math.dist(spot, bot.position)))
        bot.spot, bot.route = spot, [tuple(step) for step in self.ground.way(bot.position, spot) or along(self.match.place, bot.position, spot)]

    def firm(self, bot):
        """Whether the height at which he is can be right: where a player has walked, near a place of the level scripts, or on a level way. The client puts
        enemies on the ground, but not players."""
        x, y, z = bot.position
        height = self.ground.heights.get((round(x), round(z)))
        if height is not None and abs(height - y) < 0.5 or bot.route and abs(bot.route[0][1] - y) < LEVEL:
            return True
        return any(abs(spot[1] - y) < LEVEL and math.dist((spot[0], spot[2]), (x, z)) < NEAR for spot in (*net(self.match.place), *([bot.spot] if bot.spot else [])))

    def go(self, bot, now, seconds):
        zone = self.match.game.zones.get(bot.goal)
        if now >= bot.thinks or not bot.spot or not (bot.goal or bot.route) or zone and zone.owner == bot.others.pvp.camp:
            self.think(bot, now)
        self.step(bot, seconds)

    def step(self, bot, seconds):
        """On along his way."""
        room, before = RUN * bot.traits.pace * seconds, bot.position
        while room > 0 and bot.route:
            to = bot.route[0]
            away = math.dist(bot.position, to)
            if away < CLOSE and len(bot.route) > 1:
                bot.route.pop(0)
                continue
            if away < 0.05:
                bot.route.pop(0)
                break
            step = min(room, away)
            bot.yaw = math.atan2(to[0] - bot.position[0], to[2] - bot.position[2])
            bot.position = tuple(a + (b - a) * step / away for a, b in zip(bot.position, to))
            height = self.ground.heights.get((round(bot.position[0]), round(bot.position[2])))
            if height is not None and abs(height - bot.position[1]) < ground.STEP:
                bot.position = bot.position[0], height, bot.position[2]
            room -= step
            bot.speed = RUN * bot.traits.pace
            if step == away:
                bot.route.pop(0)
        self.trod.learn(before, bot.position, 1)

    def dodge(self, bot, seconds):
        """Between two bursts he runs aside, so that he is no standing target. Only where a player has walked, or else a bot in this match, and where he
        goes on seeing whom he fights: so not through a wall, nor over an edge. Who holds a zone stays in it."""
        if bot.fired != bot.dodged:  # a new burst: once after each
            if bot.shots:
                return False
            bot.dodged, bot.to, whom = bot.fired, None, bot.whom.position
            x, y, z = bot.position
            ahead, side = math.atan2(whom[0] - x, whom[2] - z), random.choice((-1, 1))
            for turn in TURNS:  # best to one side; along his own way if nothing else is known
                for way in (side, -side):
                    angle, out = ahead + way * math.radians(turn), random.uniform(*DODGE)
                    spot = x + math.sin(angle) * out, z + math.cos(angle) * out
                    if bot.goal and not bot.route and bot.spot and math.dist(spot, bot.spot[::2]) > WIDE:
                        continue
                    for land in (self.ground, self.trod):
                        height = land.heights.get((round(spot[0]), round(spot[1])))
                        to = height is not None and (spot[0], height, spot[1])
                        if to and land.knows(bot.position, to) and (math.dist(to, whom) < FEELS or self.ground.knows(to, whom)):
                            bot.to = to
                            break
                    if bot.to:
                        break
                if bot.to:
                    if bot.route and not self.ground.knows(bot.to, bot.route[0]):
                        bot.route.insert(0, bot.position)  # back the same way, and then on
                    break
        if not bot.to or self.then > bot.again - READY:
            return False
        way, bot.route = bot.route, [bot.to]
        self.step(bot, seconds)
        bot.to, bot.route = bot.route[0] if bot.route else None, way
        return True

    def aside(self, bot, number, seconds):
        """Not two at the same place."""
        if self.dodge(bot, seconds):
            return
        others = [one for one in self.here if one is not bot and not one.combat.dead and math.dist(one.position, bot.position) < APART]
        if not others or not seconds:
            return
        x, z = (sum(bot.position[axis] - one.position[axis] for one in others) for axis in (0, 2))
        far = math.hypot(x, z)
        if far < 0.1:  # the very same place: each to another side
            turn = math.tau * number / len(self.here)
            x, z, far = math.sin(turn), math.cos(turn), 1.0
        step, before = RUN / 2 * seconds, bot.position
        bot.position = before[0] + x / far * step, before[1], before[2] + z / far * step
        if self.firm(bot):
            bot.speed = RUN / 2
        else:
            bot.position = before

    # ---- shooting ----
    def sees(self, bot, one):
        away = math.dist(bot.position, one.position)
        return away < FEELS or away < SEES and self.ground.knows(bot.position, one.position)

    def fight(self, bot, now):
        if bot.flies:
            self.voice.lands(bot)
        those = [one for one in self.opponents(bot) if self.sees(bot, one)]
        whom = bot.whom if bot.whom in those else min(those, key=lambda one: math.dist(one.position, bot.position), default=None)
        if whom is not bot.whom:
            bot.whom, bot.shots, bot.to = whom, 0, None
            bot.again = max(bot.again, now + random.uniform(*WAKES))
        if not whom:
            return
        bot.yaw = math.atan2(whom.position[0] - bot.position[0], whom.position[2] - bot.position[2])
        if now < bot.again:
            return
        if self.fires(bot, whom.position, now, self.hits):
            whom.others.pvp.hurt(bot, pvp.costs(bot.gun, {}, math.dist(bot.position, whom.position))[0] * bot.force, bot.gun, False)

    @property
    def hits(self):
        """The share of his shots at an opponent that hit."""
        return HITS if len(self.match.camps) == 2 else ALONE

    @property
    def voice(self):
        """How the others see a shot (bots.Bots)."""
        return self.match.session.crew.bots

    def fires(self, bot, spot, now, share):
        """One shot, that everybody sees. Returns whether it hits."""
        bot.shots = (bot.shots or random.randint(*SHOTS)) - 1
        bot.fired = now
        bot.again = now + (combat.weapon(bot.gun)[0]["intervalTime"] - 0.05 if bot.shots else random.uniform(*REST))
        hits = random.random() < share
        self.voice.shows(bot, spot if hits else [at + random.uniform(-bots.MISS, bots.MISS) for at in spot])
        return hits
