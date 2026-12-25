"""The Realm of the Nine: towers of rooms that one player goes through alone (DungeonCrawl in the client; docs/nine.md).

Tables of the client: DungeonCrawlData (the towers), DungeonCrawlGroupConfData (which pool of rooms each level has), DungeonCrawlLevelData (the
rooms of a pool), DungeonCrawlPerkData and DungeonCrawlPerkUpData (the pools of perks, and what a perk becomes when he takes it once more),
GameplayRewardData. Each room is a dungeon with a level script of its own: where he begins, the groups of enemies in waves, and the portal that
leads on. Who stands in them is worked out as in the missions (missions.cast).

A room is over when all its enemies are dead. Then the portal opens. On the way through it he chooses one of three perks, and is in the next
room. After the last one, with the boss, there is a hall where he gets his rewards."""
import functools
import math
import random
import re
import time

import combat
import gate
import missions
import rewards
import strikes

ORDER = 2  # UConst.GameplayType.Crawl: "Singularity: Order", twelve towers
DATA = "LabyrinthDataEntity"  # what has the state of a run
FIGHTING, CLEARED = 1, 2  # its stage (UConst.Dungeon)
OUTSIDE, INSIDE, CHOOSING, MOVING = -1, 0, 4, 5  # DungeonCrawl_teleportState (UConst.DCTeleportState)
OPEN = 2  # a portal (UConst.SpaceStateEffectType)
BOSS = 9  # UConst.DCLevelType
# The chests in the hall: how their names begin (first clear, silver, gold), the kind of reward (GameplayRewardData), and how good one has to be.
# Each is there three times in the level script, "can be opened", "cannot" and "is open"
CHESTS = ("首通", "Normal", 0), ("银", "DC_BasicTower_Silver", 1), ("金", "DC_BasicTower_Gold", 2)
READY, SHUT, EMPTY = "可打开", "不能开", "已打开"
CHOICES = 3
TIME, RAGE = 1, 2  # taskArgs (UConst.DCTaskArgs): seconds until the enemies are enraged, and from then on until he dies
FURY = 2.0  # so much harder they hit then; ours
CROWD = 14  # enemies at a time. Of a greater wave the others come when these are dead; that is ours
SOLID = 40.0  # metres below everything in a room: there he has fallen out of it
PORTAL = "DungeonCrawlPortal"
SETUP = re.compile(r"塔\d+定制|【.*?】")  # "made for tower 1", "difficulty 4 only"
SCRAPPED = re.compile("作废|不刷|少刷|深渊|仅难度")  # groups that are not there any more, or only in other towers
# The wave of a group: "2-Knight", "cage 2-4", "second wave of melee 1", "22". "45-L-soldiers" come when the boss has 45 percent left
WAVE = re.compile(r"第?([一二三四五六])波|刷怪笼(\d)[-_]|(\d{1,3})(?=\D|$)")
SIGNS = {sign: number for number, sign in enumerate("零一二三四五六")}
QUICK = 0.5  # seconds between two hits, for the perk tp062: from its text
# What a perk adds to a hit, by the first form of it. one: its numbers (GameplayModifierData, the same as in its text). hit: see Nine.stronger.
# Those of one hit are added up; that is ours. The other perks do nothing yet, but for tp440 (Nine.killed)
HITS = {
    "tp068": lambda one, hit: one["num_1"] * (hit["health"] > one["num_0"]),  # on enemies that have more than so much health
    "tp317": lambda one, hit: one["num_1"] * (hit["health"] < one["num_0"]),  # or less
    "tp320": lambda one, hit: one["num_0"] * (hit["life"] > one["num_1"]),  # when he has so much health himself
    "tp323": lambda one, hit: one["num_1"] * int((1 - hit["life"]) / one["num_0"] + 1e-6),  # for each percent that he has lost
    "tp341": lambda one, hit: one["num_1"] * (hit["away"] <= one["num_0"]),  # on enemies that are near
    "tp350": lambda one, hit: one["num_0"] * (hit["gun"] and not hit["weak"]),
    "tp080": lambda one, hit: one["num_0"] * hit["weak"],
    "tp095": lambda one, hit: one["num_0"] * hit["skill"],
    "tp441": lambda one, hit: one["num_1"] * (hit["gun"] and hit["since_skill"] < one["num_0"]),  # for so many seconds after a skill has hit it
    "tp367": lambda one, hit: one["num_0"] * (hit["skill"] and hit["since_gun"] < one["num_1"]),  # and after a weapon has
    "tp053": lambda one, hit: one["num_1"] * (not hit["weak"] and hit["rested"] >= one["num_0"]),  # the first one after so many seconds
    "tp062": lambda one, hit: one["num_0"] * min(hit["quick"], one["num_1"])}  # for each quick hit before it on the same enemy
HEALS = "tp440"  # an enemy that dies near him gives him health


def tower(gameplay):
    rules = combat.table("ActivityRuleData").get(str(gameplay), {})
    return combat.table("DungeonCrawlData").get(str(gameplay)) if rules.get("gameplayType") == ORDER else None


def pools(gameplay):
    """The pool of rooms of each level. The last one is that of the boss."""
    data, groups = tower(gameplay), combat.table("DungeonCrawlGroupConfData")
    return [pool for group in data["groupList"] for pool in groups[str(group)]["lpool"]] + [data["boosLpool"]]


def rooms(pool):
    return combat.table("DungeonCrawlLevelData").get(str(pool), {})


def draw(gameplay):
    """The rooms of a run."""
    found = []
    for pool in pools(gameplay):
        good = {room: row for room, row in rooms(pool).items() if row["isUse"]} or rooms(pool)
        found.append((pool, int(random.choices(list(good), [row["weight"] for row in good.values()])[0])))
    return found


def wave(name):
    """In which wave a group comes. 1 if its name does not say it."""
    found = WAVE.match(SETUP.sub("", name).strip(" -"))
    if not found:
        return 1
    sign, cage, number = found.groups()
    if sign:
        return SIGNS[sign]
    number = cage or number
    return int(number[0]) if len(number) < 3 and number == found.string else int(number)


def parted(people):
    """A wave, in parts that are not too great."""
    count = math.ceil(len(people) / CROWD)
    return [people[at::count] for at in range(count)]


@functools.lru_cache(None)
def plan(room):
    """What happens in a room, as the story of a mission (prologue.Prologue): one fight for each wave. The waves in the room of a boss are his
    help, and come when he has lost some of his health."""
    things = missions.script(room)
    row = next((rows[str(room)] for rows in combat.table("DungeonCrawlLevelData").values() if str(room) in rows), None)
    if not row or not things:
        return []
    placed = {key: tuple(missions.place(thing)) for key, thing in things.items() if missions.place(thing) and any(missions.place(thing))}
    names = {key: things[key]["Edit"].get("editName") or key for key in placed}
    known = combat.table("BasePrefab/MonsterPrefab")
    groups = [key for key in placed if things[key]["Type"] == "BatchSpawn" and not SCRAPPED.search(names[key])]
    alone = [key for key in placed if things[key]["Type"] == "Monster" and things[key].get("PrefabID") in known]
    order = sorted(groups, key=lambda key: (wave(names[key]), names[key]))
    who = missions.cast(room, things, order, sorted(alone, key=lambda key: missions.rank([things[key]["PrefabID"]])), names)
    waves = {}
    for key, kinds in who.items():
        number = 0 if missions.is_boss(kinds) else wave(names[key])
        waves.setdefault(number, []).extend(missions.stand(kinds, placed[key], missions.turn(things, things[key])))
    start = entrance(room)
    if not start:
        return []
    floor = min(y for _, y, _ in placed.values()) - SOLID
    story = [{"go": missions.GO, "at": start[0], "range": 30, "back": start, "floor": floor}]
    fights = [people for number in sorted(waves) for people in parted(waves[number])]
    if not fights:
        return []
    if row["levelType"] == BOSS and 0 in waves:
        helpers = fights[1:]
        first, last = missions.FIRST_HELP, missions.LAST_HELP
        return [*story, {"fight": missions.FIGHT, "enemies": fights[0], "help": [
            (first - (first - last) * number / max(1, len(helpers) - 1), people) for number, people in enumerate(helpers)]}]
    return story + [{"fight": missions.FIGHT, "enemies": people} for people in fights]


def entrance(room):
    """Where he begins in a room: (place, direction)."""
    things = missions.script(room)
    return next(((tuple(missions.place(thing)), math.radians(missions.turn(things, thing))) for thing in things.values()
                 if thing["Type"] == missions.BORN), None)


def scripts():
    """The level scripts of all rooms that the towers can have, for DRGATE_LEVELS (enemies.py)."""
    towers = [key for key in combat.table("DungeonCrawlData") if tower(key)]
    found = {int(room) for key in towers for pool in pools(key) for room in rooms(pool)} | {tower(key)["endHall"] for key in towers}
    return [name for room in sorted(found) for name in missions.names(room)]


def grown(root, own):
    """What the perk is when he takes it: the next form of the one that he has. None if there is no better one."""
    forms = combat.table("DungeonCrawlPerkUpData").get(root, {}).get("perkList") or [root]
    at = forms.index(own) + 1 if own in forms else 0
    return forms[at] if at < len(forms) else None


class Nine:
    """The run of a session's player. Saved in avatar["nine"]: by tower the best one ("records"), and what he wants to go on with later
    ("progress")."""
    def __init__(self, session):
        self.session = session
        self.leave()

    def leave(self):
        """He is not in a tower any more."""
        self.tower, self.rooms, self.level = None, [], 0  # level: from 1 on. The hall at the end is one more than there are rooms
        self.perks, self.choice, self.rolls = {}, {}, 0  # root -> the form that he has; what he can choose from
        self.total, self.deaths, self.revives = 0.0, 0, 0  # seconds in the rooms before, with those for each death
        self.data, self.portal, self.started, self.wait, self.done = None, None, 0.0, None, False
        self.late = False  # the time was up, and he is not back yet
        self.chests = {}  # entity -> what is in it
        self.hits, self.rest = {}, 0.0  # enemy -> (when a skill has hit it last, when a weapon, quick hits); when tp053 has helped last

    def saved(self, name):
        return self.session.avatar.setdefault("nine", {}).setdefault(name, {})

    def records(self):
        return self.saved("records")

    def progress(self):
        """For the client: where he can go on."""
        return {int(key): {"curLevel": one["level"]} for key, one in self.saved("progress").items()}

    def props(self):
        """For the login."""
        found = {"record": {int(key): dict(one) for key, one in self.records().items()}, "teleportState": OUTSIDE, "perkChoseTime": 0.0,
                 "chosePerks": {}, "hasPerks": {}, "affixPerks": {}, "syncProgress": self.progress(), "curPerkRollCnt": 0}
        return {"DungeonCrawl_" + name: value for name, value in found.items()}

    def tell(self, **props):
        self.session.set_props(self.session.avatar_id, {"DungeonCrawl_" + name: value for name, value in props.items()})

    def known(self, gameplay):
        """Whether we have what is needed for a tower."""
        return bool(tower(gameplay)) and all(any(plan(int(room)) for room in rooms(pool)) for pool in pools(gameplay))

    @property
    def room(self):
        """The dungeon that he is in or goes to."""
        return self.rooms[self.level - 1][1] if self.level <= len(self.rooms) else tower(self.tower)["endHall"]

    @property
    def scene(self):
        """CombatSceneData: how hard this room is."""
        if self.tower is None:
            return None
        data = tower(self.tower)
        return data["bossCombatSceneId"] if self.level >= len(self.rooms) else data.get(f"combatSceneId_{self.level}")

    # ---- from room to room ----
    def begin(self, gameplay, again=False):
        """He goes into a tower. The perks of its first pool are his from the start. again: he goes on where he has left it."""
        self.leave()
        data = tower(gameplay)
        self.tower, self.rooms, self.revives = int(gameplay), draw(gameplay), data["reviveTime"]
        for pool in data.get("startPerkpool", []):
            self.perks.update({root: root for root in combat.table("DungeonCrawlPerkData").get(str(pool), {})})
        before = self.saved("progress").pop(str(gameplay), None) if again else None
        if before:
            self.rooms, self.perks = [tuple(one) for one in before["rooms"]], dict(before["perks"])
            self.total, self.deaths, self.revives = before["total"], before["deaths"], before["revives"]
        self.forget(gameplay)
        self.tell(hasPerks=self.perks, chosePerks={}, perkChoseTime=0.0)
        self.go(before["level"] if before else 1)

    def keep(self):
        """He leaves, and wants to go on later, from the beginning of this room."""
        if self.tower and self.level <= len(self.rooms):
            self.saved("progress")[str(self.tower)] = {"level": self.level, "rooms": self.rooms, "perks": self.perks, "total": self.total,
                                                       "deaths": self.deaths, "revives": self.revives}
            gate.DB.save()
            self.tell(syncProgress=self.progress())

    def forget(self, gameplay):
        self.saved("progress").pop(str(gameplay), None)
        gate.DB.save()
        self.tell(syncProgress=self.progress())

    def go(self, level):
        session, me = self.session, self.session.avatar_id.decode()
        self.level, self.data, self.portal, self.started, self.wait, self.done = level, None, None, 0.0, None, False
        self.late = False
        session.set_props(session.avatar_id, {"Dungeon_dgNo": self.room})
        session.enter_dungeon(self.room, entrance(self.room), gameplayID=self.tower, isMatchEnter=level == 1,
                              matchData={"gameplayID": self.tower, "avatarData": {me: {"id": me, "roleID": session.characters.role}}})

    def arrive(self):
        """He stands in a new place."""
        if self.tower is None:
            return
        if self.session.dungeon != self.room:
            self.tell(teleportState=OUTSIDE, hasPerks={}, chosePerks={}, perkChoseTime=0.0)
            self.leave()
            return
        inside = self.level <= len(self.rooms)
        data = tower(self.tower)
        self.data = self.session.create_in_space(DATA, {
            "gameplayID": self.tower, "towerID": self.tower, "dungeonNo": self.room, "curLevel": self.level, "groupList": data["groupList"],
            "initReviveTime": data["reviveTime"], "reviveTime": self.revives, "totalTime": self.total, "taskArgs": self.limits(),
            "stage": FIGHTING, "startTime": 0.0, "endTime": time.time() + 1e6, "isDungeonStart": True, "playerAvatarCnt": 1,
            "avatarInfo": {self.session.avatar_id.decode(): self.session.strikes.player()}}, self.session.position)
        for key, thing in missions.script(self.room).items():
            if thing["Type"] == PORTAL and inside:
                spot, after = missions.place(thing), self.after()
                self.portal = self.session.create_in_space(PORTAL, {
                    **missions.ids(missions.script(self.room), key), "isEnable": 0, "nextLevelPoolNo": after[0], "nextDungeonNo": after[1]}, spot)
        self.tell(teleportState=INSIDE)
        self.session.entity_call("Match.MatchLoaded", eid=self.session.avatar_id)  # the loading screen closes
        if not inside:
            self.won()

    def after(self):
        """The next room: its pool and its dungeon."""
        hall = tower(self.tower)["endHall"]
        return self.rooms[self.level] if self.level < len(self.rooms) else (hall, hall)

    def limits(self):
        """The two countdowns of this room."""
        row = rooms(self.rooms[self.level - 1][0])[str(self.room)] if self.level <= len(self.rooms) else {}
        return {TIME: row["taskArgs"]["timeLimit"], RAGE: row["rageArgs"]["timeLimit"]} if row.get("taskArgs") and row.get("rageArgs") else {}

    @property
    def harder(self):
        """How much harder the enemies hit."""
        return FURY if self.started and not self.done and time.time() - self.started > self.limits().get(TIME, math.inf) else 1.0

    def start(self):
        """He has touched the screen: the time runs."""
        if self.data and not self.started:
            self.started, self.late = time.time(), False
            self.session.set_props(self.data, {"startTime": self.started, "levelStartTime": self.started})

    def cleared(self):
        """All enemies of the room are dead."""
        if self.done:
            return
        self.start()  # if he has not touched the screen yet: without a beginning the client counts from 1970
        self.done, now = True, time.time()
        self.total += now - self.started
        self.session.log(f"realm of the nine: tower {self.tower}, room {self.level} of {len(self.rooms)} is done")
        self.session.set_props(self.data, {"endTime": now})
        self.session.set_props(self.data, {"stage": CLEARED})
        if self.portal:
            self.session.set_props(self.portal, {"isEnable": OPEN})
        else:
            self.choose()

    def died(self):
        """It costs time, and one of so many tries."""
        if self.tower is None or not self.data:
            return
        times = tower(self.tower).get("dieAddTime") or [0.0]
        self.total += times[min(self.deaths, len(times) - 1)]
        self.deaths += 1
        self.revives -= 1
        self.session.set_props(self.data, {"totalTime": self.total, "reviveTime": max(0, self.revives)})
        if self.revives < 0:
            self.session.log("realm of the nine: lost")
            self.session.strikes.over = True
            self.session.entity_call("Dungeon.Failed", self.session.strikes.result(self.total, False), eid=self.session.avatar_id)

    # ---- the perks ----
    def offers(self):
        """Three of the perks of this level that he can still get better."""
        found = {}
        for pool in (tower(self.tower).get("perkpool") or [[]] * self.level)[self.level - 1:self.level]:
            for one in pool:
                for root, row in combat.table("DungeonCrawlPerkData").get(str(one), {}).items():
                    if form := grown(root, self.perks.get(root)):
                        found[root] = form, row["weight"]
        roots = sorted(found, key=lambda root: random.random() ** (1 / max(1, found[root][1])))[-CHOICES:]
        return {root: found[root][0] for root in roots}

    def choose(self):
        """He flies through the portal. The window with the perks opens, if there are any after this room."""
        if self.tower is None or self.choice or self.level > len(self.rooms):
            return
        self.choice = self.offers()
        if self.choice:
            self.tell(teleportState=CHOOSING, chosePerks=self.choice, curPerkRollCnt=0)
            self.tell(perkChoseTime=time.time())
        else:
            self.move()

    def select(self, root):
        if root in self.choice:
            self.perks[root] = self.choice[root]
            self.session.set_attr(self.session.avatar_id, ["DungeonCrawl_hasPerks", root], self.perks[root])
            self.move()

    def move(self):
        self.choice = {}
        self.tell(perkChoseTime=0.0, chosePerks={}, teleportState=MOVING)
        self.wait = time.monotonic() + 1.0

    def tick(self, now):
        """Ten times a second."""
        if self.wait and now > self.wait:
            self.go(self.level + 1)
        elif self.started and not self.done and not self.session.combat.dead and (
                time.time() - self.started > sum(self.limits().values() or [math.inf])):
            self.session.log("realm of the nine: the time is up")
            self.started, self.late = 0.0, True
            self.session.combat.show(hp=0.0, shield=0.0)
            self.session.combat.die(None, self.session.back or entrance(self.room))
        elif self.late and not self.session.combat.dead:
            self.start()  # he is back, and so are the countdowns

    def numbers(self, root):
        return combat.table("GameplayModifierData").get(self.perks[root], {}).get("params") or {}

    def stronger(self, monster, enemy, weak, how):
        """How much harder a hit of his is thanks to his perks. how: the id of the weapon, or the number of the skill."""
        if not self.perks:
            return 1.0
        session, now, never = self.session, time.monotonic(), -math.inf
        skilled, shot, quick = self.hits.get(monster, (never, never, 0))
        quick = quick + 1 if now - max(skilled, shot) < QUICK else 0
        gun, skill = isinstance(how, str), isinstance(how, int)
        hit = {"health": session.monsters[monster] / max(1.0, session.full[monster]), "life": session.combat.life["hp"] / session.combat.full["hp"],
               "away": math.dist(session.position, enemy.pos), "weak": bool(weak), "gun": gun, "skill": skill, "quick": quick,
               "since_skill": now - skilled, "since_gun": now - shot, "rested": now - self.rest}
        more = {root: HITS[root](self.numbers(root), hit) for root in self.perks if root in HITS and self.numbers(root)}
        if more.get("tp053"):
            self.rest = now
        self.hits[monster] = now if skill else skilled, now if gun else shot, quick
        return 1 + sum(more.values())

    def killed(self, enemy):
        if HEALS in self.perks and math.dist(self.session.position, enemy.pos) <= self.numbers(HEALS)["num_0"]:
            self.session.combat.heal(self.numbers(HEALS)["num_1"] * self.session.combat.full["hp"])

    # ---- the end ----
    def won(self):
        """He is in the hall. The faster he was the more he gets: once for the first time, for silver and for gold, and something each time."""
        session, ways = self.session, combat.table("GameplayRewardData").get(str(self.tower), {})
        limits, seconds, best = tower(self.tower).get("scoreTime") or [0.0, 0.0], self.total, self.records().get(str(self.tower))
        score = sum(seconds <= limit for limit in limits[:2])  # 2: gold, 1: silver
        found = [(ways.get(kind, {}).get("default" if best or worth else "first_replace") or {}).get("rewardID") for _, kind, worth in CHESTS]
        self.records()[str(self.tower)] = {"levelRecord": len(self.rooms), "finishScore": max(score, (best or {}).get("finishScore", 0)),
                                           "finishTime": min(seconds, (best or {}).get("finishTime", math.inf))}
        gate.DB.save()
        session.log(f"realm of the nine: tower {self.tower} won in {seconds:.0f} s")
        session.set_attr(session.avatar_id, ["DungeonCrawl_record", self.tower], self.records()[str(self.tower)], gate.PROP_AMAP)
        session.set_props(self.data, {"stage": CLEARED, "isFinish": 1})
        session.entity_call("Dungeon.Succeed", session.strikes.result(seconds), eid=session.avatar_id)
        for (sign, kind, worth), reward in zip(CHESTS, found):
            self.chest(sign, kind, reward, SHUT if score < worth else EMPTY if not reward or self.had(reward) else READY)
        session.season.won(self.tower, seconds)
        session.quests.won_strike(self.tower)

    def had(self, reward):
        """Whether he can never have it again."""
        control, most, refresh = rewards.limit(reward) or (None, 0, None)
        return rewards.COUNTS.get(refresh) == "lifeCounts" and self.session.rewards.counts("lifeCounts").get(str(control), (0,))[0] >= most

    def chest(self, sign, kind, reward, state):
        """One in the hall. Without the level script he gets what is in it at once."""
        session, things = self.session, missions.script(self.room)
        key = next((key for key, thing in things.items() if thing["Type"] == missions.CHEST and (
            name := thing["Edit"].get("editName") or "").startswith(sign) and state in name), None)
        if key is None:
            if state == READY:
                session.rewards.give(reward)
            return
        props = {**strikes.CHEST, "gameplayRewardType": kind, "GuideUI_avatars": [session.avatar_id.decode()]} if state == READY else {
            "Status_state": strikes.OPENED if state == EMPTY else strikes.CLOSED}
        eid = session.create_in_space(missions.CHEST, {**missions.ids(things, key), **props}, missions.place(things[key]))
        if state == READY:
            self.chests[eid] = reward, f"{things[key]['script']}_{key}"
            session.set_attr(session.avatar_id, ["Dungeon_canPickReward", self.chests[eid][1]], [eid.decode()])

    def use(self, eid):
        """He opens a chest."""
        if eid in self.chests:
            reward, name = self.chests.pop(eid)
            self.session.set_props(eid, {"Status_state": strikes.OPENED, "GuideUI_visible": 0})
            self.session.set_attr(self.session.avatar_id, ["Dungeon_canPickReward", name], None)
            self.session.rewards.give(reward)


class Handlers:
    """The client's calls about the Realm of the Nine, for GateSession."""
    def cs_TimeStart(self, eid, *rest):
        self.nine.start()

    def cs_DungeonCrawl__StartPerkChose(self, eid, *rest):
        self.nine.choose()

    def cs_DungeonCrawl__EnterPortal(self, eid, portal, *rest):
        self.nine.choose()

    def cs_DungeonCrawl__SelectPerk(self, eid, root, *rest):
        self.nine.select(root)

    def cs_DungeonCrawl__OnPlayerExitDungeon(self, eid, later=False, *rest):
        if later:
            self.nine.keep()
        self.strikes.exit()

    def cs_DungeonCrawl__RestoreProgress(self, eid, gameplay, *rest):
        self.strikes.match(gameplay, again=True)

    def cs_DungeonCrawl__ClearProgress(self, eid, gameplay, *rest):
        self.nine.forget(gameplay)

    def cs_DungeonCrawl__ExitToHaven(self, eid, *rest):
        self.strikes.exit()
