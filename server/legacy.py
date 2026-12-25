"""Legacy (Activities > Adventures, docs/legacy.md): clusters and enemies leave detritus. The player picks it up and brings it to the
Sentinel's Piece in the middle of the square. With some of it a portal opens there, to a room with a boss, who has much more. When he has brought
all that is needed, there is a chest.

The level script (Legacy_Sewer_mix) has the clusters, the places of the enemies, the rooms, the portals, the thieves and the chests, and by
"怪物范例" which enemies there are. How much something leaves, and what comes when, is ours."""
import asyncio
import functools
import math
import random
import re
import time

import combat
import enemies
import gate
import gifts
import ground
import missions
import prey

TYPE = 9  # ActivityRuleData.gameplayType
ENTITY = "LegacyDataEntity"
BEFORE, COLLECTING, AFTER, OVER = range(4)  # UConst.LegacyDungeonStatus
ITEM = 9200014  # detritus on the ground
MOST = 60  # so much he can carry (ItemData.pickupCap)
STORE = "巨像碎片"  # the Sentinel's Piece that he brings it to
ENTRANCE, CAMP = "入口雷达", "复活点2"  # where the square begins, and where he comes back to life there
POINTS = {1: (36, 180), 2: (50, 230)}  # with how much the portal opens, and how much he needs, by difficulty: read off the client's bar
WORTH = {"Normal": 2, "Elite": 6, "Head": 12, "boss": 40, "cluster": 5}  # what they leave; ours
CLUSTERS, CROWD, LEFT = 8, 14, 5  # so many clusters and enemies at the same time, and so few enemies are left when others come; ours
THIEF, STEALS = 60.0, 1.5  # seconds between two thieves, and until one has taken one more; ours
NEAR, INTO, AWAY, CLEAR = 6.0, 2.5, 15.0, 12.0  # metres: from the Sentinel's Piece, a portal, the chest, and of new enemies; ours
SQUARE, ROOMS = "", ("RL", "RM", "RR")
ENTRIES = {"RL": "普通-Hive-RL-1", "RM": "精英-Hive-RM-3", "RR": "普通-Hive-RR-2"}  # what stands where he comes into a room; ours
# How a cluster looks, and how it breaks (BaseModel "Legacy晶簇"), and its element (RoleData.elementType). Which kind it is only its name says
LOOKS = {"电弧": ("e30915", "e30916", 1), "烈日": ("e30919", "e30920", 2), "虚空": ("e30923", "e30924", 3),
         "光能": ("e31304", "e31352", None)}
SHAPE = {"charid": "s3127", "configureRBData": True, "shapeType": 1, "shapeArgs": [0.64, 0.0, 0.0], "shapeOffset": [0.0, 0.1, 0.0],
         "scaleVec3": [1.0, 1.0, 1.0], "canBeHarmedByMelee": True, "playDestroyEffectOnBroken": True}  # that of the clusters without a prefab
ACTIVE, BROKEN = 2, 3  # Status_state (UConst.SceneEntityStatus)
RACES = {"fallen": "Fallen", "cabal": "Cabal", "hive": "Hive"}  # ActivityRuleData.challengeInfoNew: names of the level script
ELEMENTS = {"arc": "电弧", "solar": "烈日", "void": "虚空"}
LIGHT = "光能"
SORTS = {"普通": 3, "狙击": 1, "精英": 1, "头目": 1}  # kinds of groups, and how many are in one; ours


def dungeon(gameplay):
    """That of an activity, if we have its level script."""
    rule = combat.table("ActivityRuleData").get(str(gameplay), {})
    place = next(iter(rule.get("dungeonList") or []), None) if rule.get("gameplayType") == TYPE else None
    return place if combat.table("DungeonData").get(str(place), {}).get("dataEntity") == ENTITY and missions.script(place) else None


def scripts():
    """For DRGATE_LEVELS (enemies.py)."""
    return missions.names(320101)


def folders(things, thing):
    """What it is in, from the inside."""
    while thing := things.get(thing["Edit"].get("parent")):
        yield thing["Edit"].get("editName") or ""


@functools.lru_cache(None)
def things(place):
    """{name: (type, spot, direction in degrees, prefab, what it is in)}"""
    all_ = missions.script(place)
    return {thing["Edit"].get("editName"): (thing["Type"], missions.place(thing), missions.turn(all_, thing), thing.get("PrefabID"),
                                            " ".join(folders(all_, thing))) for thing in all_.values() if missions.place(thing)}


@functools.lru_cache(None)
def who(place, race):
    """Which enemies there are of each sort: {sort: prefabs}."""
    found = {sort: [] for sort in SORTS}
    for name, (kind, _, _, prefab, around) in things(place).items():
        if kind == "Monster" and f"{race} 怪物范例" in around:
            found[next((sort for sort in ("精英", "头目") if sort in name), "狙击" if re.search("狙击|辅助", name) else "普通")].append(prefab)
    found["狙击"] = found["狙击"] or found["普通"]
    return found


@functools.lru_cache(None)
def groups(place, race, room=SQUARE):
    """The groups of the square, or of a room: [(sort, spot, direction)]."""
    return [(name[:2], tuple(spot), turn) for name, (kind, spot, turn, _, _) in things(place).items()
            if kind == "BatchSpawn" and re.fullmatch(rf"({'|'.join(SORTS)})-{race}-{room or '[LMR]'}-\d+", name)]


@functools.lru_cache(None)
def clusters(place, room=SQUARE):
    """Those of the square, or of a room: {spot: [names]}. At each spot there is one for each element, and one without."""
    found = {}
    for name, (kind, spot, *_) in things(place).items():
        if kind == "LegacyDestructibleCrystal" and re.fullmatch(rf"({'|'.join(LOOKS)})水晶-{room or '(O|W[LMR]|[0-9])'}-\d+", name):
            found.setdefault(tuple(round(v) for v in spot), []).append(name)
    return found


def start(place):
    """Where he begins: (place, direction)."""
    return next((tuple(spot), math.radians(turn)) for kind, spot, turn, *_ in things(place).values() if kind == missions.BORN)


class Legacy:
    """The run of a session's player."""
    def __init__(self, session):
        self.session = session
        self.leave()

    def leave(self):
        self.data, self.plan, self.until = None, None, 0.0
        self.place, self.race, self.stage, self.room = None, None, BEFORE, SQUARE
        self.carried, self.stored = 0, 0
        self.clusters = {}  # entity -> (spot, element)
        self.kind = LIGHT  # that of the clusters with an element
        self.boss = None
        self.thief, self.stolen, self.next, self.area = None, 0, math.inf, None  # who steals, how much, when the next one comes or takes more

    @property
    def rule(self):
        return combat.table("ActivityRuleData").get(str(self.session.strikes.gameplay), {})

    @property
    def points(self):
        return POINTS.get(self.rule.get("difficulty"), POINTS[1])

    @property
    def box(self):
        """The name of the chest."""
        return f"关底宝箱-{self.race}-1"

    def run(self):
        """The properties of its data entity, for the beginning."""
        return {"stage": BEFORE, "roomAvailable": 1, "stageTimeout": 0, "stealing": 0, "collect": 0, "totalCollect": 0,
                "maxCollect": self.points[-1], "collectorID": "", "effectLvl": 0, "stolenNumber": 0}

    def tell(self, **props):
        self.session.set_props(self.data, props)

    def begin(self, data):
        self.leave()
        self.data, self.place = data, self.session.dungeon
        info = self.rule.get("challengeInfoNew") or [*RACES, *ELEMENTS]  # an activity has one race and one element, a playlist more, in this order
        self.race, self.kind = random.choice(list(zip([RACES[name] for name in info if name in RACES],
                                                      [ELEMENTS[name] for name in info if name in ELEMENTS])))
        self.plan, self.until = self.game(), time.monotonic() + 1.0

    def tick(self, now):
        if self.plan and now >= self.until:
            self.until = now + next(self.plan, math.inf)

    def spot(self, name):
        return tuple(things(self.place)[name][1])

    def near(self, name, metres):
        return self.session.position is not None and math.dist(self.session.position, self.spot(name)) < metres

    # ---- the course ----
    def game(self):
        session, strikes = self.session, self.session.strikes
        for a, b in ground.lanes([spot for kind, spot, *_ in things(self.place).values() if kind in ("BatchSpawn", "Monster", missions.BORN)]):
            session.enemies.ground.learn(a, b, 1)
        strikes.create("DropItemCollectEntity", STORE, Status_state=ACTIVE)
        self.tell(collectorID=strikes.things[STORE].decode())
        session.back = start(self.place)
        while not self.near(ENTRANCE, 14.0) and not self.near(STORE, 25.0):
            yield 0.5
        self.stage, self.next = COLLECTING, time.monotonic() + THIEF
        session.back = self.spot(CAMP), math.radians(things(self.place)[CAMP][2])
        self.tell(stage=COLLECTING)
        self.show()
        yield from self.collect(lambda: self.stored >= self.points[0])
        self.portal("M", True)
        yield from self.collect(lambda: self.stored >= self.points[-1] or self.near("传送门范围M", INTO))
        self.portal("M", False)
        if self.stored < self.points[-1]:
            yield from self.visit(random.choice(ROOMS))
            yield from self.collect(lambda: self.stored >= self.points[-1])
        self.stage = OVER
        self.clear()
        self.show()
        self.tell(stage=AFTER, stealing=0)
        session.log(f"legacy: {self.stored} stored")
        while session.combat.dead:
            yield 0.5
        yield 2.0
        self.tell(stage=OVER)
        if not self.near("结尾是否传送判定范围", AWAY):
            session.teleport(*session.back)
            yield 2.0
        strikes.won()

    def collect(self, enough):
        while not enough():
            self.grow()
            self.reinforce()
            if not self.room:
                self.steal(time.monotonic())
                if self.carried and self.near(STORE, NEAR) and not self.session.combat.dead:
                    self.store()
            yield 0.5

    def visit(self, room):
        """A room with a boss. The portal back opens when he is dead."""
        session, before = self.session, self.session.back
        self.clear()
        self.room, wait = room, self.next - time.monotonic()
        session.back = self.spot(ENTRIES[room]), math.radians(things(self.place)[f"传送门范围{room}"][2])
        session.log(f"legacy: room {room}")
        session.teleport(*session.back)
        name = random.choice([name for name, (kind, _, _, prefab, _) in things(self.place).items()
                              if kind == "Monster" and re.fullmatch(rf"首领.+-{room}-\d", name) and f"_{self.race}_" in prefab])
        _, spot, turn, prefab, _ = things(self.place)[name]
        self.boss = session.enemies.come("legacy", [prefab], spot, math.radians(turn), None, {}).members[0]
        yield from self.collect(lambda: self.boss is None)
        self.portal(room, True)
        yield from self.collect(lambda: self.near(f"传送门范围{room}", INTO))
        self.portal(room, False)
        self.clear()
        self.room, self.next, session.back = SQUARE, time.monotonic() + max(10.0, wait), before
        session.teleport(self.spot("传送门范围M"), math.pi)
        yield 2.0

    def portal(self, name, on):
        for number in (1, 2, 3):
            effect, strikes = f"传送门特效{name}{number}", self.session.strikes
            if on:
                strikes.create("SceneEffect", effect)
            elif effect in strikes.things:
                self.session.remove_entity(strikes.things.pop(effect))

    def clear(self):
        """He goes to another place, or it is over: nobody stays here."""
        for eid in [*self.clusters]:
            self.shatter(eid)
        for enemy in self.session.enemies.alive():
            self.session.enemies.vanish(enemy)
        self.thief_gone()

    def grow(self):
        """New clusters in the place of those that he has destroyed."""
        taken = {spot for spot, _ in self.clusters.values()}
        free = [spot for spot in clusters(self.place, self.room) if spot not in taken]
        while len(self.clusters) < min(CLUSTERS, len(clusters(self.place, self.room))) and free:
            spot = free.pop(random.randrange(len(free)))
            names, strikes = clusters(self.place, self.room)[spot], self.session.strikes
            name = random.choice([name for name in names if name[:2] in (LIGHT, self.kind)] or names)
            idle, breaks, element = LOOKS[name[:2]]
            strikes.create("LegacyDestructibleCrystal", name, Status_state=ACTIVE, maxhp=100.0, hp=100.0, camp=3, **SHAPE,
                           canReportIdleEffectID=idle, customDestroyEffect=breaks)
            self.clusters[strikes.things.pop(name)] = spot, element

    def hit(self, eid, spell):
        """Whether the player has hit a cluster. One hit is enough, but one with an element needs the same: the client says so. spell: with an
        ability."""
        if eid not in self.clusters:
            return False
        spot, element = self.clusters[eid]
        gear = None if spell else self.session.equipped.get(self.session.slot)
        if element in (None, gifts.element(self.session, gear and gear[1])):
            self.leave_there(WORTH["cluster"], spot)
            self.shatter(eid)
        return True

    def shatter(self, eid):
        del self.clusters[eid]
        self.session.set_props(eid, {"hp": 0.0, "Status_state": BROKEN})
        asyncio.get_running_loop().call_later(3, self.session.remove_entity, eid)

    def reinforce(self):
        alive = len(self.session.enemies.alive())
        if alive <= LEFT:
            found = [group for group in groups(self.place, self.race, self.room)
                     if self.session.position is None or math.dist(group[1], self.session.position) > CLEAR]
            for sort, spot, turn in random.sample(found, min(len(found), 6)):
                if alive >= CROWD:
                    break
                prefabs = random.choices(who(self.place, self.race)[sort], k=SORTS[sort])
                for prefab, place, turned in missions.stand(prefabs, spot, turn):
                    self.session.enemies.come("legacy", [prefab], place, math.radians(turned), None, {})
                alive += len(prefabs)
        self.session.enemies.hunt()

    # ---- the thief ----
    def steal(self, now):
        """From time to time a thief goes to the Sentinel's Piece and takes from it, until he is killed."""
        session = self.session
        if self.thief is None:
            if self.stored and now >= self.next:
                name = random.choice([name for name, (_, _, _, prefab, around) in things(self.place).items()
                                      if "偷块怪" in around and f"_{self.race}_" in (prefab or "")])
                _, spot, turn, prefab, _ = things(self.place)[name]
                self.thief = session.enemies.come("thief", [prefab], spot, math.radians(turn), None, {}).members[0]
                self.thief.led, self.stolen, self.next = True, 0, math.inf
                self.area = random.choice([name for name, (kind, *_) in things(self.place).items() if kind == "LegacyThiefArea"])
        elif self.next == math.inf:
            if math.dist(self.thief.pos, self.spot(self.area)) < 2.0:
                session.strikes.create("LegacyThiefArea", self.area, Status_state=ACTIVE, monsterID=self.thief.eid.decode())
                self.next = now + STEALS
                self.tell(stealing=1)
            elif not self.thief.way:  # he has just come, or has seen the player
                at = self.spot(self.area)
                session.enemies.walk(self.thief, session.enemies.ground.way(self.thief.pos, at) or [list(at)], enemies.RUN)
        elif now >= self.next and self.stored:
            self.next, self.stored, self.stolen = now + STEALS, self.stored - 1, self.stolen + 1
            self.tell(collect=self.stored, totalCollect=self.stored + self.carried, stolenNumber=self.stolen)

    def thief_gone(self):
        if self.thief:
            if self.area in self.session.strikes.things:
                self.session.remove_entity(self.session.strikes.things.pop(self.area))
            if self.session.monsters.get(self.thief.eid, 0) > 0:
                self.session.enemies.vanish(self.thief)
            self.thief, self.stolen, self.next = None, 0, time.monotonic() + THIEF
            self.tell(stealing=0, stolenNumber=0)

    # ---- detritus ----
    def leave_there(self, number, spot):
        for _ in range(number):
            turn, away = random.uniform(0, math.tau), random.uniform(0.5, 2.5)
            self.session.rewards.lay(ITEM, (spot[0] + away * math.sin(turn), spot[1], spot[2] + away * math.cos(turn)))

    def killed(self, enemy):
        """The player has killed an enemy."""
        if self.stage != COLLECTING:
            return
        if enemy is self.boss:
            self.boss = None
            self.leave_there(WORTH["boss"], enemy.pos)
        elif enemy is self.thief:
            self.leave_there(WORTH["Elite"] + self.stolen, enemy.pos)
            self.thief_gone()
        else:
            self.leave_there(WORTH.get(prey.tier(enemy.prefab_id)[1], WORTH["Head"]), enemy.pos)

    def pick(self):
        """He has walked over some."""
        if self.stage == COLLECTING and self.carried < MOST:
            self.carried += 1
            self.show()
            self.tell(totalCollect=self.stored + self.carried)

    def store(self):
        number, self.carried = self.carried, 0
        self.stored += number
        self.show()
        self.tell(collect=self.stored, totalCollect=self.stored)
        self.session.entity_call("OnPlayerStore", self.session.avatar_id.decode(), number, eid=self.data)

    def show(self):
        """How much he carries, on the left of the screen."""
        me, name = self.session.avatar_id, "Task_etsResourceData"
        if self.stage != COLLECTING:
            self.session.set_attr(me, [name, "nodeID"], "", gate.PROP_STR)
            return
        for key, value, oper in (("name", "", gate.PROP_STR), ("icon", combat.table("ItemData")[str(ITEM)]["icon"], gate.PROP_STR),
                                 ("limit", MOST, gate.PROP_INT), ("value", self.carried, gate.PROP_INT), ("nodeID", STORE, gate.PROP_STR)):
            self.session.set_attr(me, [name, key], value, oper)
