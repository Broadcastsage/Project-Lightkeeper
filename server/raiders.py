"""Bots in Shifting Gates (docs/shifting_gates.md): they take the empty places of the six fireteams, as in the live game.

They look, move and shoot as the bots of the other matches between players do (pvpbots.py). What they do here is ours: they go from one group of enemies
to the next, collect Data, store it in a terminal, go through a gate to another sector now and then, and shoot at rivals they meet. Those in the
fireteam of a player go where he goes, and leave the Data on the ground to him.

They run in the match (rivals.Match) and not in the session of a player, because everybody can leave it. Where no player is there are no enemies either
(trove.Trove.people): there a bot only waits as long as a fight would take, and has his Data."""
import collections
import functools
import math
import random
import re
import time
import types

import bots
import combat
import contracts
import missions
import pvpbots
import surprises

MORE = [("[Bot]" + name, *look) for name, look in zip(("Isolde", "Marek", "Tamsin", "Orrin", "Petra", "Lucan", "Yara", "Dorian", "Senna", "Emeric", "Nadia", "Corwin"),
                                                      (("h308", "a803"), ("h102", "a203")) * 6)]
ENTERS = (2.0, 9.0)  # seconds after the gates have opened
FIGHTS = (5.0, 9.0)  # seconds that he needs for a group of enemies where no player is
STORES = 1.5  # seconds at a terminal
FULL = (8, 28)  # so much Data he carries before he goes to a terminal: each time another number
HURRIES = 35.0  # seconds before the end when he stores what he has
MOVES_ON = 0.1  # how often he goes to another sector instead of to the next enemies
FOLLOWS = (2.0, 5.0)  # seconds until those of his fireteam come after a player into another sector
AWAY = 45.0  # metres from their player at which those of his fireteam still look for enemies
THERE = 60.0  # metres: with a player so near, enemies are really there, or have just been killed
LIES, SPOTS = 4.0, 30.0  # seconds that Data has to lie before a bot takes it, and metres from where he sees it
HITS = 0.25  # as in the other matches of teams
DUEL, PEACE = 9.0, (20.0, 40.0)  # seconds that two bots shoot at each other, and until such a bot does it again: they are here for the Data
SHOOTS = 40.0  # metres: enemies that are not farther away
UNSURE, CROWD = 35.0, 25.0  # metres that enemies seem farther away, by chance, and for each bot who is on his way there


def names(count):
    return list({one[0]: one for one in pvpbots.names(99) + MORE}.values())[:count]


@functools.lru_cache(None)
def things(sector):
    """What the level scripts have in a sector: ({name: spot} of the groups of enemies, [spots of the terminals], {way: spot} of the gates out of it, all spots)"""
    import trove  # it has rivals, which has this module
    place = next(iter(trove.combat.table("ActivityRuleData").get("7000103", {}).get("dungeonList") or []), None)
    named = trove.names(place)
    groups = {name: spot for name, (spot, *_) in trove.groups(sector).items()}
    area = [spot for name, (_, thing) in named.items() if name and name[0] == sector and (spot := missions.place(thing)) and
            thing["Type"] in ("TroveRebornPoint", "VirtualCoordinatePoint")]
    near = [*groups.values(), *map(tuple, area)]

    def ours(spot):
        return near and min(math.dist(spot, one) for one in near) < 60.0

    terminals = [tuple(missions.place(thing)) for _, thing in named.values() if thing["Type"] == "TroveItemCollectEntity"]
    gates = {found[1]: tuple(missions.place(thing)) for name, (_, thing) in named.items()
             if thing["Type"] == "DoubleRadarPortal" and (found := re.search(r"→([ABC]\d)", name)) and found[1][0] != sector}
    terminals, gates = [*filter(ours, terminals)], {way: spot for way, spot in gates.items() if ours(spot)}
    return groups, terminals, gates, sorted({*near, *terminals, *gates.values()})


@functools.lru_cache(None)
def net(sector):
    return pvpbots.mesh(things(sector)[3])


class Field:
    """What a pvpbots.Squad asks of its match."""
    rules, over, game, camps = None, False, types.SimpleNamespace(zones={}), ()

    def __init__(self, match, place):
        self.match, self.place = match, place

    @property
    def session(self):
        """One of the players: his client has shown how a body moves, and enemies are as strong for a bot as for him."""
        return next(iter(self.match.here() or self.match.members()), None) or self.match.first

    def here(self):
        return [*self.match.here(), *self.match.squad.here]

    def side(self, one):
        return self.match.camps.get(one)


class Voice(bots.Bots):
    """How others see and hear a shot of his."""
    def tells(self, bot, name, *args):
        for one in bot.seen_by():
            one.entity_call(name, *args, eid=bot.avatar_id)


class Raider(pvpbots.Fighter):
    def __init__(self, match, name, role, body):
        super().__init__(match.first, name, role, body)
        self.trove = types.SimpleNamespace(match=match, camp=None, carried=0, stored=0, beaten=0, sector=None, data=None, close=False)  # as trove.Trove
        self.strikes = types.SimpleNamespace(session=self, kills=0, deaths=0, counts=collections.Counter(),
                                             over=False, player=self.card, numbers=self.numbers, ended=lambda: None)
        self.arena = None  # Prime Anomaly fight of the player he follows
        self.errand, self.limit, self.busy = None, random.randint(*FULL), None  # (what, about what) he is on his way for; when he has enough; until when he is at it
        self.enters = random.uniform(*ENTERS)
        self.duel, self.peace = None, 0.0  # since when he shoots at another bot, and until when he does not

    @property
    def force(self):
        return surprises.FORCE if self.trove.close else 1.0

    def support(self, close):
        """As Trove.support."""
        if close != self.trove.close:
            self.trove.close, body = close, self.combat
            times = surprises.SHIELD if close else 1 / surprises.SHIELD
            body.full["shield"] *= times
            self.others.public["maxshield"] = body.full["shield"]
            for one in self.seen_by():
                one.set_props(self.avatar_id, {"maxshield": body.full["shield"]})
            body.show(shield=body.life["shield"] * times)

    def seen_by(self):
        return [one for one in self.trove.match.here() if one.others.shown.get(self.avatar_id) is self and one.settled]

    def beaten(self):
        """Some of his Data lies there, as when a rival has defeated him."""
        self.trove.match.squad.fallen(self)

    def loading(self):
        """As Strikes.card, for the loading screen."""
        match = self.trove.match
        return {"id": self.avatar_id.decode(), "uid": 0, "name": self.avatar["name"], "roleID": self.characters.role, "camp": self.trove.camp,
                "teamNo": match.beside(self) + 1, "team_level": 1, "chapter_level": 1, "plaqueID": 0, "curTitle": 0, "curRankTitle": {}, "guildBrief": "",
                "troveRank": 1, "gameplayEvent": match.event}

    def card(self, **more):
        return super().card(**{"id": self.avatar_id.decode(), "inSpace": True, "level": 1, "camp": self.trove.camp, "score": 0.0, "killNum": self.strikes.kills, "deadNum": self.strikes.deaths, **more})

    def numbers(self):
        """As Strikes.numbers, for the result."""
        import trove
        return {trove.SCORE: float(self.trove.stored), "trovePlayerKill": self.trove.beaten,
                **self.card(isRobot=True, weapons={}, bondData={}, roleSettleEmoteSlots={}, curRankTitle={}, showDynamic=0, haloEffectLevel=0, signFlag=0,
                            rolePrimeLevel=0, roleAwokeFlag=0, entryTypeDict={})}


class Squad(pvpbots.Squad):
    """All bots of a match."""
    hits = HITS

    def __init__(self, match, count, place):
        super().__init__(Field(match, place), 0)
        self.gates = match
        self.here = [Raider(match, *one) for one in names(count)]
        self.free, self.ways = {}, {}  # (sector, name of a group) -> when a bot can find enemies there again; camp -> its first gate

    @functools.cached_property
    def voice(self):
        return Voice(self.gates.first)

    def line_up(self, spot, yaw):
        """At the bottom of the tower, beside the players."""
        import crew
        for number, one in enumerate(self.gates.camps):
            if one in self.here:
                one.put(crew.beside(spot, yaw, number), yaw)

    def seen(self, session):
        """Those that the client of a player gets."""
        if not self.here or self.gates.ends and time.time() >= self.gates.ends:
            return []
        return [bot for bot in self.here if bot.trove.sector == session.trove.sector]

    # ---- ten times a second ----
    def tick(self, now):
        import trove
        if self.then is not None and now - self.then < 0.09:  # every player of the match asks for it
            return
        seconds, self.then = min(1.0, now - self.then) if self.then is not None else 0.0, now
        match, players = self.gates, self.gates.here()
        if not self.here or not players:
            return
        self.voice.moves = max((one.crew.bots.moves for one in players), key=lambda moves: len(moves.known))
        self.learn(players)
        begun = match.ends - trove.PLAY if match.ends else math.inf
        for number, bot in enumerate(self.here):
            bot.host = bot.crew.lead = next((one for one in players if one.trove.sector == bot.trove.sector), players[0])
            bot.others.pvp.ails.tick(now)
            bot.combat.tick(now, seconds)
            if bot.combat.dead:
                if now >= bot.combat.rises:
                    self.rise(bot)
                continue
            bot.speed = 0.0
            bot.support(match.close(bot))
            if begun <= time.time() < match.ends:
                if bot.trove.sector:
                    self.act(bot, number, now, seconds)
                elif time.time() >= begun + bot.enters:
                    self.enter(bot)
            self.pose(bot, number, now)
        for one in players:
            for bot in self.here:
                if one.others.shown.get(bot.avatar_id) is bot and not bot.combat.dead:
                    one.others.place(bot, bot.speed)

    def act(self, bot, number, now, seconds):
        lead = self.lead(bot)
        if lead and lead.trove.sector != bot.trove.sector:
            if not bot.errand or bot.errand[0] != "follow":
                bot.errand, bot.busy, bot.route = ("follow", None), now + random.uniform(*FOLLOWS), []
            elif now >= bot.busy:
                self.enter(bot)
            return
        self.follow_arena(bot, lead)
        self.fight(bot, now)
        if bot.whom not in self.here:
            bot.duel = None
        elif bot.duel is None:
            bot.duel = now
        elif now > bot.duel + DUEL:
            bot.whom, bot.shots, bot.duel, bot.peace = None, 0, None, now + random.uniform(*PEACE)
        if bot.whom:
            self.aside(bot, number, seconds)
        elif not bot.arena:
            self.go(bot, now, seconds)

    def follow_arena(self, bot, lead):
        """Follow a teammate through the portal. Stay near him until the return trip."""
        fight = next((one.fight for one in lead.trove.hunt.all if one.inside), None) if lead else None
        if fight is bot.arena and (not fight or math.dist(bot.position, lead.position) <= SHOOTS / 2):
            return
        bot.arena = fight
        bot.errand, bot.route, bot.busy, bot.whom = None, [], None, None
        if lead:
            import crew
            bot.put(crew.beside(lead.position, lead.yaw, 1 + self.gates.beside(bot)), lead.yaw)
        else:
            self.enter(bot)  # his player has left the match

    def lead(self, bot):
        """The player whom he goes with, if there is one in his fireteam."""
        return next((one for one in self.gates.teams[bot.trove.camp] if one not in self.here and one.trove.match is self.gates and one.arrived and one.trove.sector), None)

    def mates(self, bot):
        """Whether he belongs to the fireteam of a player who has not gone through a gate yet."""
        return any(one not in self.here and one.trove.match is self.gates for one in self.gates.teams[bot.trove.camp])

    def enter(self, bot):
        """Out of a gate: the one of his player, or else that of his fireteam."""
        lead, camp = self.lead(bot), bot.trove.camp
        if lead:
            way = min((lead.trove.sector + number for number in "12"), key=lambda way: math.dist(self.born(way)[0], lead.position))
        elif self.mates(bot):
            return
        else:
            way = self.ways.setdefault(camp, random.choice([sector + number for sector in "ABC" for number in "12"]))
        self.arrive(bot, way)

    def born(self, way):
        import trove
        return trove.born(self.match.place, "出生点" + way)

    def arrive(self, bot, way):
        import crew
        spot, yaw = self.born(way)
        bot.arena = None
        bot.trove.sector, bot.errand, bot.busy, bot.whom, bot.route = way[0], None, None, None, []
        bot.put(crew.beside(spot, yaw, 1 + self.gates.beside(bot)), yaw)

    # ---- what he does ----
    def near(self, bot, metres, players=None):
        """Whether a player is so near."""
        return any(one.trove.sector == bot.trove.sector and one.position and math.dist(one.position, bot.position) < metres for one in players or self.gates.here())

    def points(self, bot, lead):
        """Nearby points in quests a player has started. Helpers stay close to their player."""
        for one in self.gates.inside(bot.trove.sector):
            for quest in one.trove.quests.now.values():
                for eid, point in quest.points.items():
                    if quest.parts[eid] in quest.deed.left and (not lead or math.dist(point.spot, lead.position) < AWAY):
                        yield point.spot

    def errands(self, bot):
        """A chest or sphere still near the teammate who can see it. Only help our own camp."""
        lead = self.lead(bot)
        if not lead or lead.trove.sector != bot.trove.sector:
            return
        for quest in lead.trove.quests.now.values():
            if quest.deed.started_by != bot.trove.camp or quest.plan["kind"] not in ("chest", "spheres"):
                continue
            for eid, key in quest.parts.items():
                if key in quest.deed.left and math.dist(quest.spot(key), lead.position) < AWAY:
                    yield quest, eid

    def detector(self, bot):
        """A working detector in a sector with a player. Without a player there are no drops to collect."""
        return next((spot for one in self.gates.inside(bot.trove.sector) for spot in one.trove.detector.spots()), None)

    def think(self, bot, now):
        """What he does next."""
        mine, sector = bot.trove, bot.trove.sector
        groups, terminals, gates, _ = things(sector)
        lead, late = self.lead(bot), time.time() > self.gates.ends - HURRIES
        bot.busy = None
        if mine.carried >= bot.limit or late and mine.carried:
            open_ = [spot for spot in terminals if spot in self.gates.terminals()] or terminals
            if open_:
                return self.set_out(bot, ("store", None), min(open_, key=lambda spot: math.dist(spot, bot.position)))
        pile = None if lead else min(self.lying(bot, now), key=lambda one: math.dist(one[1], bot.position), default=None)
        if pile:
            return self.set_out(bot, ("loot", pile[0]), pile[1])
        if not late:
            point = min(self.points(bot, lead), key=lambda spot: math.dist(spot, bot.position), default=None)
            if point and math.dist(point, bot.position) < AWAY:
                if math.dist(point, bot.position) < contracts.RADIUS:
                    bot.errand, bot.busy, bot.route = ("point", point), now + 1.0, []
                    return
                return self.set_out(bot, ("point", point), point)
        if lead and not late:
            for quest, eid in self.errands(bot):
                spot, task = quest.spot(quest.parts[eid]), ("help", (quest, eid))
                if math.dist(spot, bot.position) < AWAY and not any(one.errand == task for one in self.here if one is not bot):
                    return self.set_out(bot, task, spot)
        if not lead and not late:
            spot = self.detector(bot)
            if spot and math.dist(spot, bot.position) < 3 * SPOTS and sum(
                    one is not bot and one.errand == ("detector", spot) for one in self.here) < 2:
                if math.dist(bot.position, spot) < SPOTS / 2:
                    bot.errand, bot.busy, bot.route = ("detector", spot), now + 1.0, []
                    return
                return self.set_out(bot, ("detector", spot), spot)
        if gates and not lead and not late and random.random() < MOVES_ON:
            way = min(gates, key=lambda way: math.dist(gates[way], bot.position))
            return self.set_out(bot, ("gate", way), gates[way])
        around = lead.position if lead else bot.position
        those = {name: spot for name, spot in groups.items() if now >= self.free.get((sector, name), 0.0) and (not lead or math.dist(spot, around) < AWAY)}
        if not those:
            if lead and math.dist(bot.position, lead.position) > 6.0:
                x, y, z = lead.position
                turn = random.uniform(0, math.tau)
                return self.set_out(bot, ("wait", None), (x + 4.0 * math.sin(turn), y, z + 4.0 * math.cos(turn)))
            bot.errand, bot.busy, bot.route = ("wait", None), now + 1.0, []
            return None
        taken = [one.errand for one in self.here if one is not bot and one.errand and one.trove.sector == sector]
        name = min(those, key=lambda name: math.dist(those[name], around) + random.uniform(0, UNSURE) + CROWD * taken.count(("hunt", name)))
        return self.set_out(bot, ("hunt", name), those[name])

    def set_out(self, bot, errand, spot):
        bot.errand, bot.spot = errand, spot
        found = self.ground.way(bot.position, spot) if self.near(bot, THERE) else None  # where nobody sees it the simple way will do
        bot.route = [tuple(step) for step in found or pvpbots.through(net(bot.trove.sector), bot.position, spot)]

    def go(self, bot, now, seconds):
        if bot.errand and bot.errand[0] == "help" and bot.errand[1] not in self.errands(bot):
            bot.errand = None
        if bot.errand and bot.errand[0] == "point" and bot.errand[1] not in self.points(bot, self.lead(bot)):
            bot.errand = None
        if bot.errand and bot.errand[0] == "detector" and (self.lead(bot) or self.detector(bot) != bot.errand[1] or self.lying(bot, now)):
            bot.errand = None
        what = bot.errand[0] if bot.errand else None
        if what in (None, "follow"):
            self.think(bot, now)
        elif what in ("hunt", "gate") and bot.route and self.gates.spots and self.lying(bot, now) and not self.lead(bot):
            self.think(bot, now)  # he sees Data on his way
        if bot.route:
            self.step(bot, seconds)
            return
        what, about = bot.errand
        if bot.busy is None:
            bot.busy = now + {"store": STORES, "hunt": random.uniform(*FIGHTS), "help": 2.0}.get(what, 0.0)
            return
        if what == "hunt" and self.near(bot, THERE):  # those enemies are real: he shoots at them, or somebody has killed them already
            if self.foes(bot) and now < bot.busy:
                return
            self.free[bot.trove.sector, about] = now + 10.0
        elif now < bot.busy:
            return
        else:
            self.done(bot, what, about, now)
        bot.errand = None

    def done(self, bot, what, about, now):
        import trove
        mine, match = bot.trove, self.gates
        times = 2 if time.time() > match.ends - trove.FINAL else 1
        if what == "store" and mine.carried:
            match.store(mine.camp, mine.carried)
            mine.stored, mine.carried, bot.limit = mine.stored + mine.carried, 0, random.randint(*FULL) * times
            match.tell()
        elif what == "help" and about in self.errands(bot):
            quest, eid = about
            if math.dist(bot.position, quest.spot(quest.parts[eid])) < 6.0:
                quest.finish(eid, bot)
        elif what == "gate":
            self.arrive(bot, about)
        elif what == "loot":
            if item := match.take(about):
                self.gets(bot, trove.DATA[item])
        elif what == "hunt":
            _, _, elite, number = trove.groups(mine.sector)[about]
            self.free[mine.sector, about] = now + trove.AGAIN
            self.gets(bot, (number - int(elite) + trove.WORTH["Elite"] * int(elite)) * times)

    def gets(self, bot, number):
        import trove
        most = trove.MOST * (2 if time.time() > self.gates.ends - trove.FINAL else 1)
        bot.trove.carried = min(most, bot.trove.carried + number)
        self.gates.tell()

    def lying(self, bot, now):
        """Data on the ground that he can take: [(its number, spot)]"""
        return [(uid, spot) for uid, (spot, sector, since) in self.gates.lying().items()
                if sector == bot.trove.sector and now - since > LIES and math.dist(spot, bot.position) < SPOTS]

    # ---- fighting ----
    def opponents(self, bot):
        peace = time.monotonic() < bot.peace
        return [one for one in super().opponents(bot) if one.trove.sector == bot.trove.sector and not one.others.pvp.over and not (peace and one in self.here)]

    def firm(self, bot):
        """The ground of these places is level enough (pvpbots.Squad.firm is for stairs)."""
        return True

    def foes(self, bot):
        """The enemies near him that fight already: [(who runs them, enemy)]"""
        if bot.arena:
            fight = bot.arena
            if fight.over:
                return []
            owner = fight.session
            return [(owner, enemy) for group in fight.groups for enemy in group.members
                    if math.dist(enemy.pos, bot.position) < SHOOTS and owner.crew.bots.open(enemy)]
        found = []
        for group in [*self.gates.standing.get(bot.trove.sector, {}).values()]:
            owner = group.owner or bot.host
            if group.alert and owner.trove.match is self.gates:
                found += [(owner, enemy) for enemy in group.members if math.dist(enemy.pos, bot.position) < SHOOTS and owner.crew.bots.open(enemy)]
        return found

    def fight(self, bot, now):
        super().fight(bot, now)
        if bot.whom or now < bot.again:
            return
        owner, enemy = min(self.foes(bot), key=lambda one: math.dist(one[1].pos, bot.position), default=(None, None))
        if not enemy:
            bot.shots = 0
            return
        if not bot.route:
            bot.yaw = math.atan2(enemy.pos[0] - bot.position[0], enemy.pos[2] - bot.position[2])
        hits = self.fires(bot, enemy.pos, now, bots.HITS)
        if hits:
            owner.crew.bots.hit(bot, enemy, owner.crew.bots.strength(bot, enemy) * bot.force)
            if owner.monsters.get(enemy.eid, 0) <= 0:
                self.kills(bot, owner, enemy)

    def kills(self, bot, owner, enemy):
        """What the enemy leaves lies there for everybody."""
        import trove
        bot.strikes.kills += 1
        if bot.arena:
            owner.trove.hunt.killed(enemy)
            if enemy is bot.arena.boss:
                return  # the boss drops a nucleus and Data of his own
        times = 2 if owner.trove.double else 1
        owner.trove.drop(trove.WORTH["Elite" if enemy.prefab_id.endswith("_Elite") else "Normal"] * times, enemy.pos)

    def fallen(self, bot, by=None):
        """A rival, or an enemy, has defeated him: some of his Data lies there. If nobody is there to see it, the other one has it."""
        import trove
        lost, there = self.gates.falls(bot.trove.carried)
        bot.trove.carried -= lost
        bot.errand, bot.route, bot.busy, bot.whom = None, [], None, None
        those = self.gates.inside(bot.trove.sector)
        if those:
            those[0].trove.drop(there, bot.position)
        elif by in self.here:
            self.gets(by, there)
        self.gates.tell()

    def rise(self, bot):
        """Where he comes back to life: at the nearest point that is not too near."""
        import trove
        spots = [tuple(missions.place(thing)) for name, (_, thing) in trove.names(self.match.place).items()
                 if thing["Type"] == "TroveRebornPoint" and name[0] == bot.trove.sector and "团灭" not in name]
        far = [spot for spot in spots if math.dist(spot, bot.position) > 25.0] or spots or [bot.position]
        bot.arena = None
        bot.put(min(far, key=lambda spot: math.dist(spot, bot.position)), bot.yaw)
        bot.combat.stand_up(bot.yaw)
