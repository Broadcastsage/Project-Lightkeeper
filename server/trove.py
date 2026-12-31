"""Shifting Gates (Activities > Season, docs/shifting_gates.md; in the client "Trove"): eight minutes in three sectors. Enemies leave Data. The
player picks it up, not more than a certain number, and stores it in one of the Transmission Terminals. Gates lead from one sector to another.

The live game is for six fireteams of three. What the players of a match have together is in rivals.py; here is the course of one of them."""
import functools
import json
import math
import os
import random
import re
import time

import anomaly
import camps
import combat
import contracts
import detectors
import gate
import ground
import lesson
import missions
import rewards
import rivals
import strikes
import surprises

TYPE, ENTITY = 20, "TroveDataEntity"  # ActivityRuleData.gameplayType
ENEMIES = "S2_Trove_monster"  # a level script that no dungeon names
READY, PLAY, FINAL = 30.0, 480.0, 90.0  # ConstData TROVE_READY_TIME, TROVE_PLAY_TIME, and the last of TROVE_STAGE_DISPLAY_TIME: seconds
SECTORS = {"A": 3, "B": 2, "C": 1}  # letter in the level scripts -> UConst.TroveAreaFlag: Aeronautic Campus, Ice Field, Arcology
DATA = {9200007: 1, 9200017: 4, 9200010: 10}  # what lies on the ground -> how much it is (BuffInfo 1718, InitialStackNum)
PIECE, LARGE = 9200007, 9200010
CARRIED, MOST = 1718, 100  # the buff that counts what he carries, and its MaxStackNum; twice as much at the end (GuideContent 40098)
LOST = 25  # so much a player loses when he dies (TROVE_AVATAR_DEATH_DROP_COUNT)
STORE = 1015  # InteractData "Trove存储器"
FINALE, FULL = "ts01191", "ts01153"  # MessageData: "Final Moments: Double drops"; that he cannot carry more
SCORE = 4009  # what the page with the result calls the Data that a player has stored
ACTIVE = 2  # Status_state
TO_BOSS, TO_DETECTOR, TO_GATE = 1 << 32, 2 << 32, 3 << 32  # the same of a catapult, TROVE_ACTIVE_TO_...: where it throws
WORTH = {"Normal": 1, "Elite": 5}  # the level script: an enemy has the reward Battle_52, one piece, once or five times
PRIZE = 20  # a High-Value Target; ours
RACES = {"A": ("fallen",), "B": ("hive",), "C": ("fallen", "hive")}  # by the High-Value Targets of the sector
GROUP = re.compile(r"[ABC]-(?:[大中]区(?:存)?小队|[大中]区(?:存)?氛围|入口).*?(-[NE])?$")
CROWD, SEES, CLEAR, GONE, AGAIN = 16, 90.0, 16.0, 130.0, 25.0  # so many enemies at the same time; metres: near enough, too near, and too far;
# seconds until a group is there once more. Ours
TARGET = 60.0  # seconds between two High-Value Targets; ours
INTO, HAND = 3.5, 9.0  # metres: into a gate, and from a terminal; ours
FILM = "iec_trove02_intro"  # the client shows it by itself in the first match of a player, and never again
# How good a match was (ConstData): what so much stored Data is worth (TROVE_BLOCK_TO_REWARD), the place (TROVE_RANKING_TO_REWARD) and each rival that he has
# defeated (TROVE_KILL_TO_REWARD); from so much on he gets the reward of a level (TROVE_SCORE_TO_LEVEL)
STORED = (1, 50), (101, 200), (151, 300), (301, 400), (400, 451), (501, 501), (701, 550)
PLACES, KILL = {1: 400, 2: 300, 3: 200, 4: 100, 5: 0, 6: 0}, 20
LEVELS = (0, 1), (200, 2), (400, 3), (700, 4), (900, 5)
TOP, BOX = "出生点主塔2", "宝箱1"  # where the player is at the end, on top of the tower, and the chest there


def dungeon(gameplay):
    """That of an activity, if we have all its level scripts: without one of them the clock would start, and no gate would open."""
    rule = combat.table("ActivityRuleData").get(str(gameplay), {})
    place = next(iter(rule.get("dungeonList") or []), None) if rule.get("gameplayType") == TYPE else None
    if not place:
        return None
    needed = missions.names(place)
    if lesson.SCRIPT not in needed:
        needed = [*needed, ENEMIES]
    return place if not missions.lacks(f"Shifting Gates {place}", tuple(needed)) and missions.script(place) else None


def scripts():
    """For DRGATE_LEVELS (enemies.py)."""
    return [*missions.names(490101), lesson.SCRIPT, ENEMIES, *contracts.LEVEL.values(),
            *(boss[0] for sector in anomaly.BOSSES.values() for boss in sector.values())]


@functools.lru_cache(None)
def enemies():
    """The level script with the enemies: {name: (type, spot, direction in degrees, prefab, folder)}"""
    try:
        with open(os.path.join(missions.LEVELS, ENEMIES + ".json"), encoding="utf-8") as f:
            return listed(json.load(f)["Entities"])
    except OSError:
        return {}


def listed(things):
    return {thing["Edit"].get("editName"): (thing["Type"], tuple(missions.place(thing)), missions.turn(things, thing), thing.get("PrefabID"),
                                            things.get(thing["Edit"].get("parent"), {}).get("Edit", {}).get("editName"))
            for thing in things.values() if missions.place(thing)}


@functools.lru_cache(None)
def names(place):
    """{name: (key, thing)} of the dungeon."""
    return {thing["Edit"].get("editName"): (key, thing) for key, thing in missions.script(place).items()}


@functools.lru_cache(None)
def groups(sector):
    """Where groups of enemies stand: {name: (spot, direction, whether one of them is an elite, how many)}. The level script does not say who."""
    return {name: (spot, turn, name.endswith("-E"), 2 if "氛围" in name else 4)
            for name, (kind, spot, turn, _, _) in enemies().items()
            if kind == "BatchSpawn" and name[0] == sector and not name.endswith("Vex") and GROUP.match(name)}


@functools.lru_cache(None)
def who(race, elite):
    """Enemies of a race, from the examples in the level script."""
    return [prefab for name, (kind, _, _, prefab, folder) in enemies().items()
            if kind == "Monster" and folder == race and ("精英" in name) == elite]


@functools.lru_cache(None)
def targets(sector):
    """The High-Value Targets, without those of an event of the Vex: [(prefab, spot, direction)]"""
    return [(prefab, spot, turn) for name, (kind, spot, turn, prefab, folder) in enemies().items()
            if kind == "Monster" and folder == "HVT" and name[0] == sector and "_Vex_" not in prefab]


@functools.lru_cache(None)
def icons(place):
    """What the map shows, by the thing that it stands for: {key of a thing of the level script: key of the icon}"""
    return {icon["bindEntity"]: key for key, icon in combat.table("Ets2Data/TroveMapIconData").items()
            if place in icon.get("spaceID", []) and icon.get("bindEntity") in missions.script(place)}


def born(place, name):
    things = missions.script(place)
    thing = names(place)[name][1]
    return tuple(missions.place(thing)), math.radians(missions.turn(things, thing))


def start(place):
    """At the bottom of the tower: (place, direction)."""
    if lesson.SCRIPT in missions.names(place):
        return born(place, "出生点 0374")
    x, y, z, yaw, *_ = combat.table("DungeonData")[str(place)]["bornPos"]["1"]
    return (x, y, z), yaw


class Trove:
    """The match of a session's player."""
    PLAY, FINAL, TOTAL, SECTORS, SCORE, PIECE = PLAY, FINAL, READY + PLAY, SECTORS, SCORE, PIECE

    def __init__(self, session):
        self.session, self.data = session, None
        self.match = self.coming = None  # rivals.Match: the one that he is in, and the one that he is on his way into
        self.surprises = surprises.Surprises(self)
        self.close, self.looks = False, 0.0  # Close Range Support: whether somebody of his team is near, and when that is looked up again
        self.leave()

    def loading(self):
        """More about the player for the loading screen. The client also takes the event of the match from there; without it its film never ends."""
        match = self.coming or self.match
        return {"camp": match.camps[self.session], "teamNo": match.beside(self.session) + 1, "troveRank": self.session.research.state()["rank"], "gameplayEvent": match.event}

    @property
    def event(self):
        return self.match.event if self.match else surprises.AMMO

    def scarce_ammo(self):
        """Only the regular match has Ammo Emissary. The tutorial also reports its event number."""
        return bool(self.match and self.data and self.sector and not self.lesson and self.event == surprises.AMMO and time.time() < self.ends)

    @property
    def camp(self):
        """That of his team."""
        return self.match.camps[self.session] if self.match else rivals.CAMPS[0]

    @property
    def shared(self):
        """Whether the enemies of the match are there for several players."""
        return bool(self.match and self.match.many)

    @property
    def leads(self):
        """Whether he is the one who does it for all in his sector."""
        return not self.match or self.match.leads(self.session)

    def draw(self, what):
        """Chance, the same for all players of the match."""
        return self.match.draw(what) if self.match else random

    def leave(self):
        """He goes to another place: into the match that he is on his way to, or out of all."""
        self.surprises.put_down()
        before, self.match, self.coming = self.match, self.coming, None
        self.reset()
        if before and before is not self.match:
            before.tell()  # his team carries less now

    def reset(self):
        if self.data:
            self.session.research.sync_cards(leaving=True)
            self.session.research.tick_cards(over=True)
            self.session.set_props(self.session.avatar_id, {"camp": 2, "Trove_areaFlag": 0})
        self.support(False)
        self.data, self.plan, self.until, self.map = None, None, 0.0, None
        self.sector, self.ends, self.double = None, math.inf, False
        self.carried, self.stored, self.marked = 0, 0, False  # marked: the client has the buff
        self.beaten = 0  # how many rivals he has defeated
        self.terminals, self.bank = {}, []  # entity -> spot; their lights
        self.icons = set()  # what the map shows, of the things that come and go
        self.quests, self.detector = contracts.Quests(self), detectors.Detector(self)
        self.hunt, self.surprises = anomaly.Hunt(self), surprises.Surprises(self)
        self.lesson = None  # in the tutorial
        self.pads = {}  # name of a catapult -> [entity, where it throws]
        self.target = None  # in the tutorial
        self.goal = None  # where the lift has to go

    @property
    def box(self):
        return "宝箱" if self.lesson else BOX

    @property
    def born(self):
        """In the tutorial this is where the gate to the Ice Field leads."""
        return combat.table("DungeonData")[str(self.map)]["bornPos"]["1"]

    @property
    def most(self):
        return MOST * (2 if self.double else 1)

    # ---- the state of the match ----
    def run(self):
        """The properties of its data entity, for the beginning."""
        return {"troveScore": {camp: self.match.score(camp) for camp in self.match.teams}}

    def tell_score(self, camp, name, value):
        self.session.set_attr(self.data, ["troveScore", camp, name], value, gate.PROP_INT)

    @property
    def place(self):
        """That of his team in the match, from 1 on."""
        return self.match.place(self.camp)

    def more(self):
        """For the page with the result."""
        return {"campRanking": {camp: self.match.place(camp) for camp in self.match.teams}, "teamRanking": self.place}

    def extra(self):
        """What is in the chest besides: the reward for how much his team has stored, for its place and for the rivals that he has defeated.
        This is how the client counts (TroveDataEntity.GetExtraRewardPlayerData)."""
        stored = self.match.stored[self.camp]
        points = PLACES[self.place] + KILL * self.beaten + max((worth for least, worth in STORED if stored >= least), default=0)
        level = max(level for least, level in LEVELS if points >= least)
        ways = combat.table("GameplayRewardData").get(str(self.session.strikes.gameplay), {}).get("Normal", {})
        self.session.log(f"shifting gates: {self.stored} Data, place {self.place}, {self.beaten} rivals, {points} points, level {level}")
        return [ways[f"trove_lv_{level}"]["rewardID"]] if f"trove_lv_{level}" in ways else []

    def begin(self, data):
        self.reset()
        self.data, self.map = data, self.session.dungeon
        if lesson.SCRIPT in missions.names(self.map):
            self.lesson = lesson.Lesson(self)
            for terminal in ("A", "B"):
                self.make("图标-存储器" + terminal)
            self.banks()
            self.throw()
        self.plan, self.until = self.lesson.course() if self.lesson else self.game(), time.monotonic() + 1.0

    def tick(self, now):
        if self.match:
            self.match.squad.tick(now)
            if self.data and now >= self.looks:
                self.looks = now + 0.5
                self.support(self.match.close(self.session))
        if self.lesson and self.data:
            self.hunt.tick(now)
            if self.lesson.rivals:
                self.lesson.fight(now)
        if self.plan and now >= self.until:
            self.until = now + next(self.plan, math.inf)

    def support(self, close):
        """Close Range Support begins or ends for him. His shield is as full as before: nobody gets some by going to and fro (ours)."""
        if close != self.close:
            self.close = close
            self.session.feats.refit()

    @property
    def force(self):
        """What all his hits are multiplied with."""
        return surprises.FORCE if self.close else 1.0

    @property
    def shield(self):
        """And how much shield he has at most."""
        return surprises.SHIELD if self.close else 1.0

    def near(self, spot, metres):
        return self.session.position is not None and math.dist(self.session.position, spot) < metres

    # ---- the course ----
    def game(self):
        session, film = self.session, 0.0
        if self.match.contest:
            session.others.pvp.enter(self.camp, self.match.killed, fair=False)
            session.others.pvp.over = True  # until it begins
        else:
            session.set_props(session.avatar_id, {"camp": self.camp})
        if not session.avatar.get("troveFilm"):
            session.avatar["troveFilm"] = True
            gate.DB.save()
            film = combat.table("TimelineMovieData").get(FILM, {}).get("movieTime", 0.0)
        while not self.match.begins(session, film):
            yield 0.2
        self.ends = self.match.ends
        if kept := self.match.kept.pop(session, None):  # he has lost the connection, and is back
            self.carried, self.stored, self.beaten, session.strikes.kills, session.strikes.deaths, session.strikes.counts = kept
            self.show()
        session.set_props(self.data, {"startTime": self.ends - PLAY, "endTime": self.ends})
        session.back, self.goal = start(self.map), born(self.map, TOP)[0]
        for a, b in ground.lanes([spot for spot, *_ in [*groups("A").values(), *groups("B").values(), *groups("C").values()]]):
            session.enemies.ground.learn(a, b, 1)
        self.furnish()
        session.research.begin()
        session.research.sync_cards()
        self.hunt.begin()
        self.detector.begin(self.ends - PLAY)
        self.surprises.begin(self.ends - PLAY)
        ways = {tuple(missions.place(names(self.map)[f"Trove传送门{number}"][1])): way  # six gates; which leads where is ours
                for number, way in enumerate(("A1", "A2", "B1", "B2", "C1", "C2"), 1)}
        while not self.sector and time.time() < self.ends:  # who goes through no gate must not stay for ever
            if time.time() >= self.ends - PLAY:
                session.others.pvp.over = False
                way = next((way for spot, way in ways.items() if self.near(spot, INTO + 1.0)), None)
                if way:
                    self.arrive(way)
            self.hunt.tick(time.monotonic())
            yield 0.25
        self.goal, there = None, 0.0
        while time.time() < self.ends:
            if not self.double and time.time() > self.ends - FINAL:
                self.finale()
            if not session.combat.dead:
                self.hunt.tick(time.monotonic())
                self.surprises.tick(time.monotonic())
                session.research.tick_cards()
            if not session.combat.dead and not self.hunt.inside:
                self.travel()
                self.people(time.monotonic())
                self.throw()
                self.quests.tick(time.monotonic())
                self.detector.tick()
                self.home()
                there = 0.0
            elif self.hunt.inside:
                there += 0.4
                if there >= 1.0:  # a second more in the Shifting Shrine
                    there -= 1.0
                    session.research.counted(1, "TroveSurvivalInBossArea")
            yield 0.4
        self.finish()
        for _ in range(6):
            if session.combat.dead:  # he can still press REVIVE on the map
                yield 0.5
        session.combat.revive()  # else he would never see the result: the client closes that map when it comes (TroveDataEntity.Succeed)
        session.back = born(self.map, TOP)
        session.teleport(*session.back)
        yield 2.0
        session.research.won(self.place)
        session.strikes.won()

    def furnish(self):
        """The gates, and two of the three terminals of each sector."""
        for name, (key, thing) in names(self.map).items():
            if thing["Type"] in ("TrovePortal", "DoubleRadarPortal"):
                self.make(name, Status_state=ACTIVE)
            elif thing["Type"] == "TroveItemCollectEntity" and not thing["Edit"].get("isStartEntity") and self.icon_of(key):  # else the map shows it
                self.session.list_append(self.data, "hideIcons", self.icon_of(key))

        self.banks()

    def banks(self, third=False):
        """The terminals that are open: two in each sector or, for a while, only the third."""
        for eid in [*self.terminals, *self.bank]:
            self.session.remove_entity(eid)
        self.terminals, self.bank = {}, []
        for name, (key, thing) in names(self.map).items():
            if thing["Type"] == "TroveItemCollectEntity" and bool(thing["Edit"].get("isStartEntity")) != third:
                state = ACTIVE if self.double else 0
                self.terminals[self.make(name, Status_state=state, **strikes.usable(STORE, 0, None))] = tuple(missions.place(thing))
                self.bank += [self.make(other["Edit"]["editName"]) for other in missions.script(self.map).values()
                              if other["Type"] == "TroveGuidePointEntity" and other["Property"].get("bindEntity") == key]

    def throw(self):
        """The catapults: they throw to the Prime Anomaly of the sector, else to the detector if there is one, else to a gate."""
        there = any(one.sector == self.sector and one.state == anomaly.ALIVE for one in self.hunt.all) or self.lesson
        way = TO_BOSS if there else TO_DETECTOR if self.detector.there else TO_GATE
        for name, (_, thing) in names(self.map).items():
            if thing["Type"] == "TroveParabolaLauncherPad":
                if name not in self.pads:
                    self.pads[name] = [self.make(name, charid=thing["Property"]["charid"], Status_state=way), way]
                elif self.pads[name][1] != way:
                    self.pads[name][1] = way
                    self.session.set_props(self.pads[name][0], {"Status_state": way})

    def mark(self, key, shown):
        """The icon of a quest or a detector comes to the map, or goes. key: of TroveMapIconData."""
        if self.data and key and shown != (key in self.icons):
            (self.icons.add if shown else self.icons.discard)(key)
            self.session.set_attr(self.data, ["showIcons", key], 1 if shown else None)

    @property
    def things(self):
        return names(self.map)

    @property
    def points(self):
        """The spots that gates lead to: {key: spot}"""
        return {key: tuple(missions.place(thing)) for key, thing in missions.script(self.map).items() if thing["Type"] == "VirtualCoordinatePoint"}

    @property
    def area(self):
        return SECTORS[self.sector]

    def icon_of(self, key):
        return icons(self.map).get(key)

    def stands(self, pattern):
        """Spots of groups of the level script with the enemies whose names fit."""
        return [spot for name, (kind, spot, *_) in enemies().items() if kind == "BatchSpawn" and pattern.fullmatch(name)]

    def make(self, name, **props):
        things = missions.script(self.map)
        key, thing = names(self.map)[name]
        return self.session.create_in_space(thing["Type"], {**missions.ids(things, key), **props}, missions.place(thing))

    def arrive(self, way):
        """He comes out of a gate."""
        session = self.session
        self.clear()
        self.quests.clear()
        self.detector.clear()
        self.sector = way[0]
        session.log(f"shifting gates: sector {way}")
        session.set_props(session.avatar_id, {"Trove_areaFlag": SECTORS[self.sector]})
        session.back = born(self.map, "出生点" + way)
        self.surprises.arrive()
        session.teleport(*session.back)

    def travel(self):
        """The gates between the sectors: their names say where they lead."""
        for name, (_, thing) in names(self.map).items():
            if thing["Type"] == "DoubleRadarPortal" and self.near(missions.place(thing), INTO) and not self.surprises.closed(name):
                self.arrive(re.search(r"→([ABC]\d)", name)[1])
                return

    def home(self):
        """Where he comes back to life: at the nearest point that is not too near."""
        spots = [tuple(missions.place(thing)) for name, (_, thing) in names(self.map).items()
                 if thing["Type"] == "TroveRebornPoint" and name[0] == self.sector and "团灭" not in name]
        far = [spot for spot in spots if not self.near(spot, 25.0)]
        if far:
            self.session.back = min(far, key=lambda spot: math.dist(spot, self.session.position)), self.session.yaw

    def finale(self):
        """The last part: twice as much of everything, and he can carry twice as much."""
        self.double = True
        self.session.set_props(self.data, {"doubleTime": self.ends})
        for eid in self.terminals:
            self.session.set_props(eid, {"Status_state": ACTIVE})
        self.session.entity_call("ShowTipsByMessageID", FINALE, eid=self.session.avatar_id)
        self.show()

    def finish(self):
        """The time is over: nobody stays, and what he still carries does not count."""
        self.clear()
        self.quests.clear()
        self.detector.stop()
        self.hunt.finish()
        self.surprises.finish()
        self.session.others.pvp.over = True
        self.session.research.tick_cards(over=True)
        self.carried = 0
        self.show()
        for eid in self.terminals:
            self.session.remove_entity(eid)
        self.terminals = {}

    # ---- enemies ----
    def clear(self):
        """He leaves the sector. Enemies that others have, too, go on without him."""
        self.session.camps.follow([], "trove")
        for group in [*self.session.enemies.groups]:
            if group.name in ("trove", "target"):
                if group.guests:
                    self.session.camps.hand_over(group)
                    continue
                self.remove(group)
                for name in [name for name, one in self.standing.items() if one is group]:
                    del self.standing[name]
        if not self.lesson and not any(one is not self.session for one in self.match.inside(self.sector)):
            match = self.match  # nobody is there any more
            match.gone.pop(self.sector, None)
            match.covers.pop(self.sector, None)
            match.deeds = {place: deed for place, deed in match.deeds.items() if place[0] != self.sector or deed.over is not None}
            match.later = {place: when for place, when in match.later.items() if place[0] != self.sector}
        self.target = None

    @property
    def standing(self):
        """The groups that are in his sector: {name: group}"""
        return self.match.standing.setdefault(self.sector, {})

    def come(self, name, kind, kinds, spot, turn):
        """A group comes, for all who are near. name: under which it stands in the sector."""
        group = self.standing[name] = self.session.enemies.come(kind, kinds, spot, turn, None, {})
        if self.shared:
            self.session.camps.share(group, "trove")
        return group

    def remove(self, group):
        for enemy in group.members:
            self.session.monsters[enemy.eid] = 0.0
        self.session.enemies.remove(group)
        camps.Camps.over(group)

    def people(self, now):
        """Groups come where he is, and go when everybody is far away."""
        session, match, there = self.session, self.match, []
        players, gone = [one.position for one in match.inside(self.sector)] or [session.position], match.gone.setdefault(self.sector, {})
        for name, group in [*self.standing.items()]:
            owner = group.owner if self.shared else session
            alive = [enemy for enemy in group.members if owner.monsters.get(enemy.eid, 0) > 0]
            if not alive:
                del self.standing[name]
                gone[name] = now + AGAIN
            elif all(math.dist(enemy.pos, player) > GONE for enemy in alive for player in players):
                if owner is session:
                    del self.standing[name]
                    self.remove(group)
            elif any(math.dist(enemy.pos, session.position) < GONE for enemy in alive):
                there.append(group)
        if self.shared:
            session.camps.follow(there, "trove")
        room = CROWD - len(session.enemies.alive())
        for name, (spot, turn, elite, number) in sorted(groups(self.sector).items(), key=lambda one: math.dist(one[1][0], session.position)):
            if room < number or math.dist(spot, session.position) > SEES:
                break
            if name not in self.standing and now > gone.get(name, 0.0) and all(math.dist(spot, player) >= CLEAR for player in players):
                races = RACES[self.sector]
                race = races[sum(map(ord, name)) % len(races)]
                kinds = random.sample(who(race, True), int(elite)) + random.choices(
                    [kind for kind in who(race, False) if "Sniper" not in kind and "Rifle" not in kind], k=number - int(elite))
                self.come(name, "trove", kinds, spot, math.radians(turn))
                room -= number
        if self.event == surprises.AMMO and targets(self.sector):
            again = match.next.setdefault(self.sector, now + TARGET / 2)
            if match.target.get(self.sector) and "target" not in self.standing:
                match.target[self.sector], again = None, now + TARGET
                match.next[self.sector] = again
            if not match.target.get(self.sector) and now > again:
                prefab, spot, turn = min(targets(self.sector), key=lambda one: abs(math.dist(one[1], session.position) - 35.0))
                match.target[self.sector] = self.come("target", "target", [prefab], spot, math.radians(turn)).members[0]

    def guard(self, spot, number):
        """A few enemies stand at a certain spot."""
        race = RACES[self.sector][0]
        kinds = random.choices([kind for kind in who(race, False) if "Sniper" not in kind and "Rifle" not in kind], k=number)
        self.come((*spot, time.monotonic()), "trove", kinds, spot, 0.0)

    def killed(self, enemy):
        """The player has killed an enemy."""
        if not self.data or not self.sector or time.time() > self.ends:
            return
        times = 2 if self.double else 1
        if self.hunt.killed(enemy):
            pass
        elif enemy is self.target or enemy is self.match.target.get(self.sector):
            self.target = None
            self.drop(PRIZE * times, enemy.pos)
            self.session.rewards.lay(rewards.HEAVY_AMMO, enemy.pos)
        else:
            times *= 2 if self.event == surprises.SPLIT else 1
            self.drop(WORTH["Elite" if enemy.prefab_id.endswith("_Elite") else "Normal"] * times + self.session.research.more(), enemy.pos)
        if not self.lesson:
            self.session.research.killed()

    # ---- Data ----
    def drop(self, number, spot, around=(0.5, 2.0)):
        """So much Data falls near a spot. around: at least and at most how many metres away."""
        for item, worth in ((LARGE, DATA[LARGE]), (PIECE, 1)):
            for _ in range(number // worth):
                turn, away = random.uniform(0, math.tau), random.uniform(*around)
                self.lay(item, (spot[0] + away * math.sin(turn), spot[1], spot[2] + away * math.cos(turn)))
            number %= worth

    def lay(self, item, spot):
        self.match.lay(self.session, item, spot)

    def took(self, uid):
        """He has taken something from the ground."""
        if self.match:
            self.match.took(self.session, uid)

    def pick(self, item):
        """He has walked over some."""
        if item == anomaly.NUCLEUS:
            self.hunt.pick()
        elif self.data and time.time() < self.ends:
            before, self.carried = self.carried, min(self.most, self.carried + DATA[item])
            if self.carried == self.most > before:
                self.session.entity_call("ShowTipsByMessageID", FULL, eid=self.session.avatar_id)
            self.show()

    def show(self):
        """How much he carries: the client counts the stacks of a buff."""
        me, path = self.session.avatar_id, ["BuffLite_syncBuffData", CARRIED]
        if self.marked and self.carried:
            self.session.set_attr(me, ["BuffLite_detailBuffData", CARRIED, "maxStackNum"], self.most, gate.PROP_INT)
            self.session.set_attr(me, [*path, "stackNum"], self.carried, gate.PROP_INT)
        elif self.marked or self.carried:
            self.marked = bool(self.carried)
            for name, value in (("syncBuffData", {"cid": CARRIED, "buffID": CARRIED, "buffLevel": 1, "stackNum": self.carried,
                                                  "casterID": me.decode()}),
                                ("detailBuffData", {"cid": CARRIED, "maxStackNum": self.most, "startTime": time.time(), "endTime": -1.0,
                                                    "duration": -1.0, "effectInterval": 1.0, "targetID": me.decode()})):
                self.session.set_attr(me, ["BuffLite_" + name, CARRIED], value if self.carried else None)
        self.session.strikes.counts[SCORE] = self.stored
        self.match.tell()

    def use(self, eid):
        """He has used a terminal: all that he carries is stored."""
        if eid in self.terminals and self.carried and self.near(self.terminals[eid], HAND):
            if not self.lesson:
                self.session.research.stored(self.carried, self.double)
            self.match.store(self.camp, self.carried)
            self.stored, self.carried = self.stored + self.carried, 0
            self.show()
        self.quests.use(eid)
        self.surprises.use(eid)
        if self.lesson:
            self.lesson.use(eid)

    def hit(self, eid):
        """Whether the player has hit something of the match that is no enemy."""
        return self.quests.hit(eid) or self.surprises.hit(eid) or self.hunt.hit(eid)

    def fallen(self):
        """He has died: some of his Data lies there."""
        self.hunt.fallen()
        self.surprises.put_down()
        if self.data and self.carried and self.session.position is not None:
            lost, there = self.match.falls(self.carried)
            self.carried -= lost
            self.show()
            self.drop(there, self.session.position)
