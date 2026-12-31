"""Bots in a PvP match (docs/bots.md): they fill both teams of Control and Clash, as the live game did.

They are bots as in a strike (bots.py): how they look, move their bodies and show a shot. But each plays for his own team: he goes to a zone that is not
theirs, or to an opponent, shoots at whom he meets, falls, and comes back where the match says. All of it is decided here, ten times a second, in the
session of the host. How they play is ours: the live behaviours were on the server.

The server knows no walls. A bot walks where a player of the match has walked before, if that leads there, and straight on if not. He shoots at an opponent
who is near, or farther away if somebody has walked straight from one to the other: then there is no wall."""
import math
import random
import time
import types

import bots
import combat
import ground
import pvp

RUN = 5.5  # metres per second
SEES, FEELS = 35.0, 12.0  # metres: whom he shoots at; so near also if nobody has walked there yet
HITS = 0.25  # the share of his shots that hit
SHOTS, REST = (3, 7), (0.9, 2.0)  # as in bots.py
WAKES = (0.3, 0.9)  # seconds until he shoots at somebody whom he has just seen
BACK = 5.0  # seconds until he comes back
AGAIN = (6.0, 12.0)  # seconds until he thinks about where to go
CROWD = 20.0  # metres that a zone seems farther away for each one of his team who is on his way there
WIDE = 3.0  # metres around the middle of a zone where they stand
CLOSE = 1.0  # metres: he is there
MORE = [("[Bot]" + name, *look) for name, look in zip(("Juno", "Calder", "Wren", "Bastian", "Odile", "Fintan", "Mireille", "Sorrel"),
                                                      (("h308", "a803"), ("h102", "a203")) * 4)]


def names(count):
    return (bots.names(99) + MORE)[:count]


class Side:
    """What Pvp is for a player, as far as others ask for it."""
    def __init__(self, bot):
        self.bot, self.camp, self.over, self.told = bot, None, False, ()

    def enter(self, camp, killed=None, birth=None, hurts=None):
        self.camp, self.told, self.over = camp, (killed, hurts), False
        self.bot.others.public["camp"] = camp

    def hurt(self, by, amount, weapon, weak, skill=None):
        """Somebody of the other team has hit him. As Pvp.hurt."""
        body, now, (killed, hurts) = self.bot.combat, time.monotonic(), self.told or (None, None)
        if self.over or body.dead or now < body.hurt or self.camp is None:
            return False
        if hurts:
            hurts(self.bot, by)
        body.lose(amount, by.avatar_id.decode(), now)
        if body.dead and killed:
            killed(self.bot, by, weapon, weak, skill)
        return True


class Fighter(bots.Bot):
    """One of them. He has what ironbar.Match asks of a session."""
    sleeps = BACK

    def __init__(self, host, name, role, body):
        super().__init__(host, name, role, body, host.position, 0.0)
        hp, shield = pvp.bare()
        self.combat.full = {"hp": hp, "shield": shield}
        self.combat.life = dict(self.combat.full)
        self.others.public.update(self.combat.full, maxhp=hp, maxshield=shield)
        self.others.pvp = Side(self)
        self.ammo = {"kinetic": (bots.WEAPONS["kinetic"], bots.WEAPONS["kinetic"])}
        self.weapons, self.back = {}, None
        self.characters = types.SimpleNamespace(role=role)
        self.wardrobe = types.SimpleNamespace(result_emotes=lambda role: {})
        self.strikes = types.SimpleNamespace(deaths=0, over=False, player=self.card, ended=lambda: None)
        self.goal, self.spot, self.thinks = None, None, 0.0  # the zone he goes to (its key), or none; the very place; when he thinks again
        self.route = []

    @property
    def last_seen(self):
        return time.monotonic()

    def arm(self):
        """His ammunition is not counted."""

    def card(self, **more):
        """As Strikes.player."""
        return {"uid": 0, "name": self.avatar["name"], "roleID": self.characters.role, "guildId": "", "guildBriefName": "", "assistNum": 0, "plaqueID": 0,
                "talentNum": 1, "roleDressID": 0, "stickersData": {}, "skinColor": {}, "reliquaryDressID": 0, **more}


class Squad:
    """All bots of a match. In Crew.bots of the host as `mind`, so that the others see them (others.py)."""
    def __init__(self, match, count):
        self.match, self.then, self.ground = match, None, ground.Ground()
        self.here = [Fighter(match.session, *one) for one in names(count)]
        self.trail = {}  # where each player was

    def tick(self, now):
        seconds, self.then = min(1.0, now - self.then) if self.then is not None else 0.0, now
        players = [one for one in self.match.session.crew.members() if one.arrived and one.settled and one.position]
        self.learn(players)
        on = self.match.game is not None and not self.match.over
        for number, bot in enumerate(self.here):
            bot.combat.tick(now, seconds)
            if bot.combat.dead:
                if on and now >= bot.combat.rises and not bot.others.revive.by:
                    self.rise(bot)
                continue
            bot.speed = 0.0
            if on:
                self.fight(bot, now)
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

    def rise(self, bot):
        bot.put(*self.match.birth(bot))
        bot.goal, bot.route, bot.thinks, bot.whom = None, [], 0.0, None
        bot.combat.stand_up(bot.yaw)

    def pose(self, bot, number, now):
        if bot.speed > bots.STILL:
            bot.stepped = now
        doing = bots.RUNS if now - bot.stepped < bots.PACE else bots.AIMS if bot.shots or now - bot.fired < bots.LOWERS else bots.STANDS
        bot.others.body = self.match.session.crew.bots.moves.body(doing, now + number * bots.STRETCH / 3)

    # ---- where he goes ----
    def opponents(self, bot):
        return [one for one in self.match.here() if self.match.side(one) != bot.others.pvp.camp and one.arrived and one.position and not one.combat.dead]

    def think(self, bot, now):
        """The nearest zone that is not theirs, but not all to the same one. If they have all of them, or there are none: to an opponent."""
        import ironbar  # it has this module
        bot.thinks, zones = now + random.uniform(*AGAIN), ironbar.zones(self.match.place) if self.match.game.zones else {}
        wanted = {key: spot for key, (_, spot) in zones.items() if self.match.game.zones[key].owner != bot.others.pvp.camp}
        if wanted:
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
            those = self.opponents(bot)
            if not those:
                return
            bot.goal, spot = None, tuple(min(those, key=lambda one: math.dist(one.position, bot.position)).position)
        bot.spot, bot.route = spot, [tuple(step) for step in self.ground.way(bot.position, spot) or [spot]]

    def go(self, bot, now, seconds):
        zone = self.match.game.zones.get(bot.goal)
        if now >= bot.thinks or not bot.spot or zone and zone.owner == bot.others.pvp.camp:
            self.think(bot, now)
        room = RUN * seconds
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
            room -= step
            bot.speed = RUN
            if step == away:
                bot.route.pop(0)

    # ---- shooting ----
    def sees(self, bot, one):
        away = math.dist(bot.position, one.position)
        return away < FEELS or away < SEES and self.ground.knows(bot.position, one.position)

    def fight(self, bot, now):
        back = self.match.session.crew.bots
        if bot.flies:
            back.lands(bot)
        those = [one for one in self.opponents(bot) if self.sees(bot, one)]
        whom = bot.whom if bot.whom in those else min(those, key=lambda one: math.dist(one.position, bot.position), default=None)
        if whom is not bot.whom:
            bot.whom, bot.shots = whom, 0
            bot.again = max(bot.again, now + random.uniform(*WAKES))
        if not whom:
            return
        bot.yaw = math.atan2(whom.position[0] - bot.position[0], whom.position[2] - bot.position[2])
        if now < bot.again:
            return
        weapon = bots.WEAPONS["kinetic"]
        bot.shots = (bot.shots or random.randint(*SHOTS)) - 1
        bot.fired = now
        bot.again = now + (combat.weapon(weapon)[0]["intervalTime"] - 0.05 if bot.shots else random.uniform(*REST))
        hits = random.random() < HITS
        back.shows(bot, whom.position if hits else [at + random.uniform(-bots.MISS, bots.MISS) for at in whom.position])
        if hits:
            whom.others.pvp.hurt(bot, pvp.costs(weapon, {}, math.dist(bot.position, whom.position))[0], weapon, False)
