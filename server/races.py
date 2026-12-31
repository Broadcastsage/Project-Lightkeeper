"""The Sparrow races (issue #96, docs/races.md): the player against five bots, twice around the track.

The client has the track (its level script) and drives everybody, the player's Sparrow and those of the bots, and says who comes past
what. The server puts the racers and the things of the track there, gives the start, counts the checkpoints, fills the nitro of the
player, tells the bots when they may use theirs, and knows who has won. What it does, and when, is that of a recorded race."""
import math
import random
import time

import combat
import enemies
import gate
import sparrow
import strikes

RACE = 22  # ActivityRuleData.gameplayType
CHOOSING = 3  # UConst.ActivityStateEnum: the player chooses his Sparrow
CHOICE = 51.0  # seconds that he has for it: after 50 the client says by itself that he is ready
WAITING, COUNTDOWN, RACING, FIRST, EVERYBODY, OVER = 1, 2, 3, 4, 5, 6  # SparrowRaceDataEntity.gameStage: 4 when the first one is there
RULES = {"totalCircle": 2, "readyTime": 3, "totalTime": 300, "afterFinishTime": 30, "rewardTime": 2, "winLimit": 3, "resetTime": 2}  # SparrowRaceData
FILM = 17.0  # seconds: the film before the start. In a recording, as what follows
AHEAD = 1.2  # the bots get under way so many seconds before the start
STOP = 1.0  # and stop so many seconds after the finish
LEAVE = 120  # seconds until the result closes by itself
BACK, INTO, OUT = "复活点", "入弯", "出弯"  # how the points on the track are called in the level script
MISSED = 4  # so many checkpoints on, one still counts. That is ours
AIR = 1.55  # so many seconds in the air fill the nitro
NITRO = {"perfectStart": 20, "pickBottle": 23, "perfectTurn": 25, "stayAir": 20, "killMonster": 18}  # percent: VehicleParams, those of v1020
BOOST, BOOST_BUFF, BOOST_SECONDS = 0.4, 1100155, 1.0  # what a belt on the track does: how much faster one is, BuffInfo, and for how long
MINE_RADIUS = 10.0  # Fallendilei.explodeRange
MINE_SLOW, MINE_BUFF, MINE_SECONDS = -0.3, 2646, 2.0  # BuffInfo's race slowdown, our strength and duration
FREEZE, STUN = 1, 2
SNOW_HITS = {FREEZE: (-0.4, 3.0), STUN: (-0.7, 1.5)}  # local speed penalties and seconds
CAMP, PLAYER_CAMP, CAMPS = 2, 115, (116, 101, 103, 102, 104)  # of the player elsewhere; in a race everybody is against everybody
TOGETHER = 116  # the camp of all of them while they choose their Sparrows
SLOW, FAST = 11, 12  # VehicleConfig of a bot of level 0, without and with nitro. That of the next level is 3 higher
PRIZES = "Racing_Reward_Win", "Racing_Reward_Lose"  # RewardDetail, if GameplayRewardData does not say it
CRUISE = 1  # the mode of Vehicle.StartAutoPilot
ROUND, IDLE = [45.0, 0.0, 0.0], [-30.0, 0.0, 0.0]  # degrees a second: the beams of a fan, and a fan without beams
STICKER = {"itemId": 0, "scale": 1.0, "vecX": 0.0, "vecY": 0.0, "vecZ": 0.0, "roll": 0.0, "pitch": 0.0, "yaw": 0.0, "use": 0, "colorId": 0}
STICKERS = {"sticker0": STICKER, "sticker1": STICKER, "sticker2": STICKER, "stickerLevel": 12}
# name, role, its body, the item and the model of the Sparrow, how good he is (0 to 2). Those of the recording, but for the names
BOTS = (("[Bot]Marlow", "h308", "a803", 6000028, "v1024", 1), ("[Bot]Vesper", "h102", "a203", 6000014, "v1011", 1),
        ("[Bot]Orrin", "h308", "a803", 6000010, "v1007", 1), ("[Bot]Tamsin", "h102", "a203", 6000007, "v1004", 2),
        ("[Bot]Kestrel", "h102", "a203", 6000008, "v1005", 0))
# Where the bottles of a group stand only the live server knew: the client has one place for all of them. Those of the recorded
# track by the number of the group; for the others a row across the track
KNOWN, BOTTLES = "race_02", {
    "": ((24.8, 282.6, 149.1), (10.6, 282.3, 136.7), (16.5, 282.3, 141.8), (13.6, 282.3, 139.4), (19.5, 282.4, 144.1), (22.5, 282.5, 146.1)),
    "1": ((-160.0, 277.8, 175.3), (-160.0, 278.2, 170.2), (-159.8, 278.5, 165.2), (-159.7, 279.9, 160.6)),
    "2": ((-492.0, 126.5, -159.7), (-492.3, 126.5, -163.7), (-492.3, 126.5, -167.5)),
    "3": ((-439.2, 120.5, -112.9), (-439.9, 121.1, -108.4), (-440.6, 121.8, -103.3), (-441.0, 123.6, -99.5)),
    "4": ((-309.4, 113.2, -204.9), (-309.5, 111.6, -201.4), (-309.7, 110.7, -196.6), (-309.9, 111.0, -192.6)),
    "5": ((9.7, 259.9, -83.5), (6.7, 259.7, -82.9), (3.2, 259.7, -83.2), (0.1, 259.7, -83.3)),
    "6": ((-511.8, 183.4, 44.4), (-508.2, 183.2, 42.5))}
ROW, ABOVE, REFILL = (-4.8, -1.6, 1.6, 4.8), 1.2, 30.0  # metres across the track and above it; seconds until a bottle is back
# The Vex beside the recorded track: the name of a group in the level script, and who stood there. On the other tracks all groups are GUARDS
VEX = {"spawner1": ["Goblin_SlapRifle_Normal"] * 5, "spawner2": ["Harpy_SlapRifle_Normal"] * 3, "spawner3": ["Goblin_SlapRifle_Normal"] * 4,
       "spawner5": ["Harpy_SlapRifle_Normal"] * 4, "spawner6": ["Goblin_SlapRifle_Normal"] * 4, "spawner9": ["Minotaur_LaserRifle_Elite"] * 2,
       "spawner11": ["Goblin_SlapRifle_Normal"] * 5, **dict.fromkeys(("牛头魔1", "牛头魔3", "牛头魔5", "牛头魔8"), ["Minotaur_LaserRifle_Elite"])}
GUARDS, BESIDE = ["Goblin_SlapRifle_Normal"] * 4, 45.0  # metres from the track: farther away it is a group of another one
AGAIN = 30.0  # seconds until a group is back


def nearest(point, start, end):
    """The spot on the way between two others that is closest to a point: (how far away it is, the spot, the direction of the way)."""
    way = [b - a for a, b in zip(start, end)]
    along = sum((p - a) * w for p, a, w in zip(point, start, way)) / (sum(w * w for w in way) or 1.0)
    spot = [a + w * min(1.0, max(0.0, along)) for a, w in zip(start, way)]
    return math.dist(point, spot), spot, math.atan2(way[0], way[2])


def scripts():
    """The level scripts of all tracks, for DRGATE_LEVELS (enemies.py)."""
    return [script for rules in combat.table("ActivityRuleData").values() if rules.get("gameplayType") == RACE
            for dungeon in rules.get("dungeonQueue") or {} for script in combat.table("DungeonData").get(str(dungeon), {}).get("startEvent", [])]


def track(dungeon, log=None):
    scripts = combat.table("DungeonData").get(str(dungeon), {}).get("startEvent", [])
    try:
        return scripts and strikes.level(scripts[0])
    except OSError:
        if log:
            log(f"race {dungeon}: its level script is missing in runtime/levels (tools/gamedata.py makes it)")


def tracks(gameplay, log=None):
    return [dungeon for dungeon in map(int, strikes.rules(gameplay).get("dungeonQueue") or {}) if track(dungeon, log)]


class Racer:
    """The player or a bot."""
    def __init__(self, eid, name, role, camp, item, model, level=None):
        self.eid, self.name, self.role, self.camp, self.item, self.model = eid, name, role, camp, item, model
        self.hits = {FREEZE: 0, STUN: 0}
        self.nitro = None  # the last configuration the bot requested
        self.level = level  # None: the player
        self.at, self.laps, self.seconds = -1, 0, 0.0  # his last checkpoint; how often he has been around; his time at the finish
        self.place = self.path = self.done = None  # where he starts, the way that a bot takes, and when he stops after the finish


class Race:
    """The race of a session's player."""
    def __init__(self, session):
        self.session = session
        self.leave()

    def leave(self):
        """He travels: the client drops everything of the old place by itself."""
        if getattr(self, "mine", None):
            self.clear_speed()
            self.session.set_props(self.session.avatar_id, {"camp": CAMP, "Vehicle_summonVehicleID": "", "Vehicle_steerVehicleID": ""})
            self.session.combat.hurt = time.monotonic()
        self.plan, self.until = None, 0.0
        self.level = self.data = self.mine = self.places = None  # mine: his Sparrow; places: where everybody starts
        self.racers, self.things, self.points = {}, {}, {}  # entity id -> Racer; entity id -> key in the level script; checkpoint -> number
        self.stage, self.since, self.first, self.end = 0, 0.0, 0.0, 0.0  # since: the start, first: when the first one was there (time.time())
        self.ready, self.loaded = None, 0  # whether he has chosen his Sparrow, None: he is not asked; percent
        self.flew, self.back = 0.0, None  # since when he flies; the last point where he would come back
        self.corner = self.clean = False  # he is in a corner, and has made no mistake yet
        self.snow, self.slowed = {}, {}  # pickup -> position and kind; bot -> speed attribute
        self.mines, self.effects = {}, {}  # armed mines by entity; speed changes by buff instance
        self.taken, self.later = {}, []  # group of bottles -> those that are gone; (when, what, its arguments)

    def tracks(self, gameplay):
        """The dungeons of a race, those that we have the level script of: any of them can come."""
        return tracks(gameplay, self.session.log)

    def known(self, gameplay):
        return strikes.rules(gameplay).get("gameplayType") == RACE and bool(self.tracks(gameplay))

    def track(self, dungeon):
        return track(dungeon, self.session.log)

    def rule(self, name):
        return combat.table("SparrowRaceData").get(str(self.session.strikes.gameplay), {}).get(name, RULES[name])

    # ---- the way to the start ----
    def search(self, gameplay, track=None):
        """What the live server did until the player was on the track (run by Strikes.tick). It looked for others for 50 seconds, and then took
        bots. Here is nobody to wait for."""
        session, player = self.session, self.session.avatar_id
        me, tracks = player.decode(), self.tracks(gameplay)
        if track is not None and track not in tracks:
            return
        dungeon = track or random.choices(tracks, [strikes.rules(gameplay)["dungeonQueue"][str(one)] for one in tracks])[0]
        session.strikes.state(gameplay, strikes.MATCHING, confirmTime=time.time(), matchCount=1)
        yield 3.0
        session.set_props(player, {"Match_matchCount": len(BOTS) + 1})
        session.entity_call("Match.MatchSuccess", eid=player)
        session.strikes.state(gameplay, strikes.FOUND, confirmTime=0.0, matchCount=0, matchDungeonNo=0)
        yield 0.2
        self.racers = {bot.eid: bot for bot in self.bots()}
        session.set_props(player, {"Match_matchDungeonNo": dungeon, "Match_quitPunish": 0})
        session.set_map(player, "Match_roleDict", {
            me: {**self.shown(), "camp": TOGETHER}, **{eid.decode(): {**self.shown(bot), "camp": TOGETHER} for eid, bot in self.racers.items()}})
        session.set_map(player, "Match_avatarState", {**{eid.decode(): 1 for eid in self.racers}, me: 0})
        session.strikes.state(gameplay, CHOOSING, confirmTime=time.time(), isMatchStart=1)
        self.ready, start = False, time.monotonic()
        while not self.ready and time.monotonic() < start + CHOICE:
            yield 0.2
        session.set_attr(player, ["Match_avatarState", me], 1)
        session.strikes.state(gameplay, strikes.STARTING, confirmTime=-1.0)
        yield 3.0
        self.enter(gameplay, dungeon)
        session.strikes.state(gameplay, strikes.PLAYING, roleDict={}, **strikes.SEARCH)

    def chosen(self):
        """The player has taken another Sparrow. Before a race, everybody sees it."""
        if self.ready is False:
            me = self.session.avatar_id
            self.session.set_attr(me, ["Match_roleDict", me.decode()], {**self.shown(), "camp": TOGETHER}, gate.PROP_AMAP)

    def enter(self, gameplay, dungeon):
        """Off to the track. The loading screen shows everybody (matchData)."""
        session, me, racers = self.session, self.session.avatar_id.decode(), self.racers
        grid = self.grid(self.track(dungeon))
        session.set_props(session.avatar_id, {"Dungeon_dgNo": dungeon})
        session.enter_dungeon(dungeon, grid[0], gameplayID=gameplay, isMatchEnter=True, exitSpaceNo=strikes.HAVEN, reason="matchstub", matchData={
            "gameplayID": gameplay, "avatarData": {
                me: {**self.shown(), "id": me},
                **{eid.decode(): self.shown(bot) for eid, bot in racers.items()}}})
        session.strikes.gameplay, self.racers, self.places = gameplay, racers, grid

    def grid(self, level):
        """The places at the start, in any order: (place, direction in radians)."""
        points = [thing for thing in level.things.values() if thing["Type"] == "BornPoint"]
        return random.sample([(level.place(point), math.radians(level.turn(point)[1])) for point in points], len(points))

    def shown(self, bot=None):
        """What the choice of the Sparrows and the loading screen show of a racer."""
        avatar, characters = self.session.avatar, self.session.characters
        if bot is None:
            return {"uid": int(avatar["roleid"]), "roleID": characters.role, "name": avatar.get("name", ""), "level": 1, "teamNo": 1,
                    "team_level": avatar.get("teamLevel", 1), "chapter_level": 1, "camp": PLAYER_CAMP, "choseState": 1, "isLeader": True, "load": 0,
                    "plaqueID": 0, "guildBrief": "", "curTitle": 0, "curRankTitle": {}, "memberList": [], "stickerData": STICKERS, "skinColor": {},
                    "roleDress": 0, "faceID": avatar.get("faceId", "fh01"), "faceCreateData": avatar.get("faceCreateData") or {},
                    "vehicleDressID": self.session.sparrow.item()}
        return {"roleID": bot.role, "name": bot.name, "lockName": bot.name[5:], "team_level": 1, "level": 1, "camp": bot.camp, "choseState": 1,
                "isLeader": True, "load": 0, "plaqueID": 0, "guildBrief": "", "uid": "", "prefabID": f"r{bot.role[1:]}_pve",
                "vehicleID": "v4001", "vehicleCharID": bot.model, "vehicleDressID": bot.item, "useSlot": "kinetic", "weapons": {},
                "weaponData": {}, "weaponID": "aw00000"}

    def bots(self):
        """Five of them, each with an entity id for the client."""
        return [Racer(gate.base64.b64encode(gate.object_id()), name, role, camp, item, model, level)
                for camp, (name, role, _, item, model, level) in zip(CAMPS, random.sample(BOTS, len(BOTS)))]

    # ---- on the track ----
    def arrive(self):
        """The player stands at the start."""
        session = self.session
        gameplay = session.strikes.gameplay
        if self.known(gameplay) and session.dungeon in self.tracks(gameplay) and (level := self.track(session.dungeon)):
            self.level, self.racers = level, self.racers or {bot.eid: bot for bot in self.bots()}
            me = Racer(session.avatar_id, session.avatar.get("name", ""), session.characters.role, PLAYER_CAMP, session.sparrow.item(),
                       session.sparrow.model())
            self.racers[me.eid] = me
            session.combat.hurt = math.inf  # nothing hurts him here
            self.plan, self.until = self.run(session.strikes.gameplay, me), 0.0

    def run(self, gameplay, me):
        """A race from the start to the result (run by tick)."""
        session, player, now = self.session, self.session.avatar_id, time.time()
        bots, script = [racer for racer in self.racers.values() if racer is not me], self.level.script
        grid = self.places or self.grid(self.level)
        for racer, (place, yaw), path in zip([me, *bots], grid, [None, *random.sample([*self.all("MonsterAIPath")], len(bots))]):
            racer.place, racer.path = place, path
            if racer is not me:
                self.create_bot(racer, yaw, now)
        self.data = session.create_in_space("SparrowRaceDataEntity", {
            "createTime": now, "gameplayID": gameplay, "gameTime": -1.0, "spaceid": session.space_id}, me.place)
        start = time.monotonic()
        while self.loaded < 100 and time.monotonic() < start + 40:  # until the player sees it
            yield 0.1
        session.entity_call("Match.SyncMatchLoadingProgress", {eid.decode(): 100 for eid in self.racers}, eid=player)
        yield 1.0
        for bot in bots:
            session.set_props(bot.eid, {"camp": bot.camp, "State_inBattle": 1, "State_isProtected": 1, "SparrowRace_mainPlayer": player.decode(),
                                        "SparrowRace_botLevel": bot.level, "belongEtsName": script})
            session.set_attr(bot.eid, ["Dress_dressData", "vehicle"], bot.item)
        session.entity_call("Match.MatchLoaded", eid=player)  # the loading screen closes
        self.mine = session.create_in_space("SparrowVehicle", {
            **self.vehicle(me, 2), "prefabID": me.model, "isFirstBorn": 0}, me.place)
        session.set_props(player, {"camp": PLAYER_CAMP, "Vehicle_summonVehicleID": self.mine.decode(), "Vehicle_steerVehicleID": self.mine.decode()})
        session.sparrow.race(self.mine)
        for bot in bots:
            session.create_in_space("MonsterVehicle", {**self.vehicle(bot, 4), "prefabID": "v4001", "camp": bot.camp}, bot.place)
            self.tell_bot(bot, "Vehicle.SyncMainClientIDByServer", player.decode(), bot.eid.decode())
        session.set_props(self.data, {"readyTime": time.time()})
        self.go_to(WAITING)
        for racer in self.racers.values():
            session.set_attr(self.data, ["avatarSRInfo", racer.eid.decode()], self.info(racer), gate.PROP_AMAP)
        self.put(*grid[0])
        self.furnish()
        yield FILM
        session.set_props(self.data, {"startTime": time.time()})
        self.go_to(COUNTDOWN)
        yield self.rule("readyTime") - AHEAD
        for bot in bots:
            self.tell_bot(bot, "Vehicle.StartAutoPilot", {"pathID": bot.path, "mode": CRUISE, "storylineName": script, "targetID": ""})
        yield AHEAD
        self.since = time.time()
        self.end = self.since + self.rule("totalTime")
        session.set_props(self.data, {"startTime": self.since, "endTime": self.end})
        self.go_to(RACING)
        while not all(racer.seconds for racer in self.racers.values()) and time.time() < self.end:
            yield 0.1
        session.set_props(self.data, {"timeOut": 1})
        self.go_to(EVERYBODY)
        yield self.rule("rewardTime")
        self.won(gameplay, me)

    def all(self, kind):
        """The things of this kind on the track: {key: thing}, by their names."""
        return dict(sorted(((key, thing) for key, thing in self.level.things.items() if thing["Type"] == kind),
                           key=lambda item: (len(item[1]["Edit"]["editName"]), item[1]["Edit"]["editName"])))

    def create(self, key, **props):
        """A thing of the track. The client knows the rest of it."""
        thing = self.level.things[key]
        eid = self.session.create_in_space(thing["Type"], {
            "belongEtsName": self.level.script, "entityKey": key, "instanceID": key, "createTime": time.time(),
            "rotation": list(self.level.turn(thing)), **props}, self.level.place(thing))
        self.things[eid] = key
        return eid

    def furnish(self):
        """What stands on the track and beside it. The client makes the belts and the points where one comes back by itself."""
        self.points = {key: number for number, key in enumerate(self.all("SparrowRaceCheckPoint"))}  # as in SparrowRaceCheckPointData
        for key, number in self.points.items():
            self.create(key, index=number)
        for key, group in self.all("NitrogenBottleGroup").items():
            self.create(key, pickBottle=[], bottleGroup=[{"bottlePos": list(place), "resetCD": REFILL} for place in self.bottles(group)])
        if self.session.dungeon == 340501:
            self.snowballs(0)
            for key in self.all("DeadBombMine"):
                self.arm(key)
        for key, fan in self.all("LaserEntity").items():
            self.create(key, MovingEnt_curRot=list(self.level.turn(fan)), MovingEnt_rotationBeginTime=time.time(), MovingEnt_speed=1.0,
                        MovingEnt_rotationPerSecond=ROUND if fan["Property"].get("activeLaserList") else IDLE, MovingEnt_needSyncRotate=0,
                        Status_state=2)
        for key in self.all("SparrowLauncher"):
            self.create(key)
        for thing in (*self.all("BatchSpawn").values(), *self.all("Monster").values()):
            kinds = VEX.get(thing["Edit"]["editName"], []) if self.level.script.startswith(KNOWN) else GUARDS
            if kinds and self.beside(self.level.place(thing))[0] < BESIDE:
                group = enemies.Group([f"Common_Vex_{kind}" for kind in kinds], list(self.level.place(thing)), 0.0)
                group.rest = AGAIN
                self.session.enemies.groups.append(group)

    def beside(self, place):
        """The nearest spot of the track, along the ways of the bots: (how far away it is, the spot, the direction in radians)."""
        ways = [[node["Property"]["node"] for node in way["Property"]["nodeList"]] for way in self.all("MonsterAIPath").values()]
        return min(nearest(place, *pair) for way in ways for pair in zip(way, way[1:]))

    def bottles(self, group):
        """Where the bottles of a group stand."""
        number = group["Edit"]["editName"].lstrip("氮气瓶组")
        if self.level.script.startswith(KNOWN) and number in BOTTLES:
            return BOTTLES[number]
        _, (x, y, z), yaw = self.beside(self.level.place(group))
        return [(x + side * math.cos(yaw), y + ABOVE, z - side * math.sin(yaw)) for side in ROW]

    def tell_bot(self, bot, what, *args):
        """A call for a bot: the player's client drives it."""
        self.session.entity_call("ForwardRPC", bot.eid.decode(), what, list(args), eid=self.session.avatar_id)

    def go_to(self, stage):
        if stage == EVERYBODY:
            self.clear_speed()
        self.stage = stage
        self.session.set_props(self.data, {"gameStage": stage})

    def vehicle(self, racer, kind):
        """The Sparrow of a racer. kind: UConst.Kind of the owner, 2 a player, 4 a bot."""
        health = {**sparrow.FIRST, **combat.table("VehicleParams").get(racer.model, {})}["vehicleHP"]
        return {"charid": racer.model, "driverID": racer.eid.decode(), "ownerID": racer.eid.decode(), "ownerType": kind,
                "createTime": time.time(), "hp": health, "maxhp": health, "finalValue": {"maxHP": health, "maxShield": 0.0, "speed": 5.5}}

    def info(self, racer):
        """What the client shows of him during the race: his place and his time."""
        bot = racer.level is not None
        return {"id": racer.eid.decode(), "uid": 0 if bot else int(self.session.avatar["roleid"]), "name": racer.name, "roleID": racer.role,
                "camp": racer.camp, "vehicleID": racer.item, "isRobot": int(bot), "inSpace": 1, "curPointIdx": racer.at,
                "lastPointIdx": racer.at, "lastRebornPointIdx": -1, "lastRebornEntityKey": "", "checkPointPassTime": 0.0,
                "circles": racer.laps, "finishTime": racer.seconds, "plaqueID": 0, "roleDressID": 0, "guildBriefName": "",
                "itemHitCnt1": racer.hits[FREEZE], "itemHitCnt2": racer.hits[STUN], "skinColor": {}, "stickersData": STICKERS, "vehicleStickersData": {**STICKERS, "flameId": 0}}

    def create_bot(self, bot, yaw, now):
        body = next(body for name, _, body, *_ in BOTS if name == bot.name)
        health = {"hp": 250.0, "maxhp": 250.0, "shield": 500.0, "maxshield": 500.0}
        self.session.create_in_space("Robot", {
            **health, "finalValue": {"maxHP": 250.0, "maxShield": 500.0, "speed": 7.2}, "name": bot.name, "prefabID": f"r{bot.role[1:]}_pve",
            "charid": body, "Role_roleID": bot.role, "camp": bot.camp, "createTime": now, "GuideUI_stamp": now, "rotation": [0.0, yaw, 0.0],
            "Reliquary_nowReliquaryID": int(bot.role[1:]), "Behavior_posture": "RunF", "Weapon_usingSlot": "kinetic",
            "TargetSelect_state": "non-combat", "Summon_ownerKind": 4, "Dress_stickerData": STICKERS, "Plaque_curPlaqueID": 0,
            "Dress_dressData": {"vehicle": bot.item, "teleportEffect": 0, "ghost": 6110002, "helmet": 0, "roleDress": 0, "reliquary": 0},
            "Equip_showWeaponItems": {slot: {"weaponID": weapon, "dyeColor": 0} for slot, weapon in (
                ("emptyhand", "aw00000"), ("kinetic", "aw14c01"), ("energy", "aw15c01"))},
            "Equip_weaponUid": {"emptyhand": "aw00000_1", "kinetic": "aw14c01_2", "energy": "aw15c01_3"},
            "Head_faceID": "fh01", "Head_faceCreateData": {
                "dataVersion": [1], "face": ["fh01"], "hairColor": [105], "faceColor": [10201], "hair": ["hch00"]}}, bot.place, bot.eid)

    # ---- the player ----
    def put(self, place, yaw):
        """His Sparrow is there from now on, and looks this way (radians)."""
        self.session.entity_call("FixedValidPosFromServer", {"position": list(place), "y": yaw}, eid=self.mine)

    def fill(self, why):
        """His nitro. How much there is for what depends on the Sparrow."""
        params = combat.table("VehicleParams").get(self.racers[self.session.avatar_id].model, {})
        self.session.entity_call("AddNosPercentInRace", params.get(why, NITRO[why]), why, eid=self.session.avatar_id)

    def killed(self):
        """He has run over somebody beside the track."""
        if self.stage in (RACING, FIRST):
            self.fill("killMonster")

    def boost(self, key):
        """He drives over a belt."""
        self.speed(BOOST_BUFF, BOOST, BOOST_SECONDS)

    def arm(self, key):
        eid = self.create(key, charid="s3027", prefabID="Fallendilei", hp=100, maxhp=100, camp=3, Status_state=0)
        self.mines[eid] = self.level.place(self.level.things[key])

    def snowballs(self, lap):
        """One pickup at each named group, projected onto the bot route like the bottles."""
        for eid in self.snow:
            self.session.remove_entity(eid)
        self.snow.clear()
        for key, group in self.all("SRItemGroup").items():
            name = group["Edit"]["editName"]
            if "第二圈" in name and not lap:
                continue
            if "冰冻组" in name:
                kind = FREEZE
            elif "眩晕组" in name:
                kind = STUN
            elif "混合组" in name:
                kind = STUN if lap else FREEZE
            else:
                continue
            _, (x, y, z), _ = self.beside(self.level.place(group))
            pos = (x, y + ABOVE, z)
            # The winter course has no other bottles. Use the normal race pickup in place of a broken SRItemGroup.
            eid = self.session.create_in_space("NitrogenBottleGroup", {
                "belongEtsName": self.level.script, "entityKey": key, "instanceID": key, "createTime": time.time(),
                "rotation": list(self.level.turn(group)), "pickBottle": [], "bottleGroup": [{"bottlePos": list(pos), "resetCD": REFILL}]}, pos)
            self.snow[eid] = pos, kind

    def pick_snow(self, eid, now):
        if self.stage in (RACING, FIRST) and not self.racers[self.session.avatar_id].seconds and eid in self.snow:
            _, kind = self.snow.pop(eid)
            self.session.remove_entity(eid)
            self.fill("pickBottle")
            self.throw(kind, now)

    def throw(self, kind, now):
        """Aim at the nearest unfinished opponent by lap and checkpoint, preferring the one ahead."""
        me = self.racers[self.session.avatar_id]

        def order(bot):
            gap = (bot.laps - me.laps) * len(self.points) + bot.at - me.at
            return abs(gap), gap < 0

        bots = [bot for bot in self.racers.values() if bot.level is not None and not bot.seconds and bot.eid not in self.slowed]
        if not bots:
            return
        bot = min(bots, key=order)
        factor, duration = SNOW_HITS[kind]
        number = next(self.session.combat.numbers)
        path = ["Attribute_attrSyncValueDict", f"vehicleExSpeedFactor@extra@Buff{MINE_BUFF}_{number}_1_{me.eid.decode()}@entity"]
        self.slowed[bot.eid] = path
        self.session.set_attr(bot.eid, path, factor)
        if bot.nitro and bot.nitro[0]:
            self.configure(bot, *bot.nitro)
        self.later.append((now + duration, self.thaw, (bot.eid,)))
        me.hits[kind] += 1
        self.note(me, **{f"itemHitCnt{kind}": me.hits[kind]})

    def thaw(self, eid):
        if path := self.slowed.pop(eid, None):
            self.session.set_attr(eid, path, None)
            bot = self.racers[eid]
            if bot.nitro and bot.nitro[0] and not bot.seconds:
                self.configure(bot, *bot.nitro)

    def configure(self, bot, on, why):
        """A snowball also interrupts nitro. Remember changes requested while the bot is slowed."""
        bot.nitro = on, why
        speed = FAST if on and bot.eid not in self.slowed else SLOW
        self.tell_bot(bot, "Vehicle.ChangeVehicleConfig", speed + 3 * bot.level, why)

    def hazards(self, now):
        """A winter mine slows the player once. Passing another during the penalty cannot stack it."""
        if self.stage not in (RACING, FIRST) or self.racers[self.session.avatar_id].seconds:
            return
        for eid, (place, _) in list(self.snow.items()):
            if math.dist(self.session.position, place) <= 5.0:
                self.pick_snow(eid, now)
        for eid, place in list(self.mines.items()):
            if math.dist(self.session.position, place) <= MINE_RADIUS:
                del self.mines[eid]
                self.session.set_props(eid, {"Status_state": 2})
                self.later.append((now + MINE_SECONDS, self.session.remove_entity, (eid,)))
                self.later.append((now + REFILL, self.arm, (self.things.pop(eid),)))
                if not any(buff == MINE_BUFF for buff, paths in self.effects.values()):
                    self.speed(MINE_BUFF, MINE_SLOW, MINE_SECONDS)

    def speed(self, buff, factor, duration):
        me, number, now = self.session.avatar_id, next(self.session.combat.numbers), time.time()
        paths = []
        self.effects[number] = buff, paths
        for path, value, oper in (
                (["BuffLite_syncBuffData", number], {
                    "cid": number, "buffID": buff, "buffLevel": 1, "stackNum": 1, "casterID": me.decode()}, gate.PROP_AMAP),
                (["BuffLite_detailBuffData", number], {
                    "cid": number, "maxStackNum": 1, "startTime": now, "endTime": now + duration, "duration": duration, "cancelType": 0,
                    "effectInterval": 0.0, "casterCamp": PLAYER_CAMP, "KeepMaxDuration": 0, "targetID": me.decode()}, gate.PROP_AMAP),
                (["Attribute_attrSyncValueDict", f"vehicleExSpeedFactor@extra@Buff{buff}_{number}_1_{me.decode()}@entity"], factor, None)):
            self.session.set_attr(me, path, value, oper)
            paths.append(path)
        self.later.append((time.monotonic() + duration, self.expire_speed, (number,)))

    def expire_speed(self, number):
        if effect := self.effects.pop(number, None):
            for path in effect[1]:
                self.session.set_attr(self.session.avatar_id, path, None)

    def clear_speed(self):
        for eid in list(self.slowed):
            self.thaw(eid)
        for number in list(self.effects):
            self.expire_speed(number)

    def fly(self, on):
        """He is in the air, or has landed."""
        if not on and self.flew and time.monotonic() > self.flew + AIR:
            self.fill("stayAir")
        self.flew = time.monotonic() if on else 0.0

    def point(self, key):
        """He comes past a point that the client has put on the track: one where he would come back, or the beginning or the end of a corner."""
        name, me = self.level.things.get(key, {"Edit": {}})["Edit"].get("editName", ""), self.session.avatar_id
        if name.startswith(BACK):
            self.back = key
            self.note(self.racers[me], lastRebornEntityKey=key)
        elif name.startswith(INTO) and not self.corner:
            self.corner = self.clean = True
            self.session.list_append(self.data, "connerAvatars", me.decode())
        elif self.corner and name.startswith(OUT):
            self.fill("perfectTurn")
            self.out()

    def out(self):
        """The corner is over, or he has made a mistake in it."""
        if self.corner:
            self.corner = False
            self.session.list_pop(self.data, "connerAvatars", 0)

    def reset(self):
        """He wants to be put back on the track."""
        me, point = self.session.avatar_id, self.level.things.get(self.back)
        place, yaw = (self.level.place(point), math.radians(point["Property"].get("rebornYaw", 0.0))) if point else self.places[0]
        self.out()
        self.session.set_props(me, {"SparrowRace_resetingRoute": 1})
        self.put(place, yaw)
        self.later.append((time.monotonic() + self.rule("resetTime"), self.session.set_props, (me, {"SparrowRace_resetingRoute": 0})))

    def pick(self, group, who, number):
        """Somebody drives through a bottle of nitro. It comes back after a while."""
        taken = self.taken.setdefault(group, [])
        if number not in taken:
            taken.append(number)
            self.session.list_append(group, "pickBottle", number)
            self.later.append((time.monotonic() + REFILL, self.refill, (group, number)))
            if who.encode() == self.session.avatar_id:
                self.fill("pickBottle")

    def refill(self, group, number):
        self.session.list_pop(group, "pickBottle", self.taken[group].index(number))
        self.taken[group].remove(number)

    # ---- who comes past what ----
    def note(self, racer, **what):
        for name, value in what.items():
            self.session.set_attr(self.data, ["avatarSRInfo", racer.eid.decode(), name], value)

    def passes(self, racer, number):
        """He is at a checkpoint. It counts if he has not left out too many, and after the last one he has been around once more."""
        now = time.time()
        if (self.stage not in (RACING, FIRST) or racer.seconds or now > self.end or type(number) is not int
                or not 0 <= number < len(self.points) or not 0 < (number - racer.at) % len(self.points) <= MISSED):
            return
        around, racer.at = number < racer.at, number
        self.note(racer, curPointIdx=number, checkPointPassTime=now, lastPointIdx=number)
        if around:
            racer.laps += 1
            self.note(racer, circles=racer.laps)
            if racer.laps == self.rule("totalCircle"):
                self.finish(racer, now)
            elif racer.eid == self.session.avatar_id and self.session.dungeon == 340501:
                self.snowballs(racer.laps)

    def finish(self, racer, now):
        if racer.eid == self.session.avatar_id:
            self.clear_speed()
        racer.seconds = now - self.since
        if not self.first:
            self.first = now
            self.session.set_props(self.data, {"firstFinishTime": now})
            self.go_to(FIRST)
            self.end = min(self.end, now + self.rule("afterFinishTime"))
            self.session.set_props(self.data, {"endTime": self.end})
        self.note(racer, finishTime=racer.seconds)
        self.session.list_append(self.data, "finishRank", racer.eid.decode())
        if racer.level is not None:
            self.later.append((time.monotonic() + STOP, self.tell_bot, (racer, "Vehicle.StopAutoPilot")))

    def won(self, gameplay, me):
        """The result: who was how fast, and what the player gets for it."""
        session, player = self.session, self.session.avatar_id
        order = sorted(self.racers.values(), key=lambda racer: (racer.seconds or math.inf, -racer.laps, -racer.at))
        best, avatar = session.avatar.setdefault("records", {}).setdefault(str(gameplay), {}), session.avatar
        done = avatar.setdefault("finished", {})
        done[str(gameplay)] = done.get(str(gameplay), 0) + 1
        if me.seconds:
            best["totalTime"] = min(me.seconds, best.get("totalTime", math.inf))
            tracks, track = avatar.setdefault("tracks", {}), str(session.dungeon)  # for the rankings, which have a board for each
            if track not in tracks or me.seconds < tracks[track]["seconds"]:
                tracks[track] = {"seconds": me.seconds, "vehicle": me.item}
        lost = not me.seconds or order.index(me) >= self.rule("winLimit")
        prizes = combat.table("GameplayRewardData").get(str(gameplay), {}).get("Normal", {})
        session.rewards.give(prizes.get(("win", "lose")[lost], {}).get("rewardID", PRIZES[lost]))
        session.entity_call("Dungeon.Succeed", {
            "mvp": order[0].eid.decode(), "isSucceed": True, "gameplayID": gameplay, "logicEndTime": time.time(),
            "totalTime": me.seconds or self.rule("totalTime"), "leaveTime": LEAVE, "delayResultUI": 0, "hightRewrad": False, "taskFlag": False,
            "recordResultData": dict(best), "avatarInfo": {racer.eid.decode(): self.result(racer) for racer in self.racers.values()}}, eid=player)
        session.set_attr(player, ["Gameplay_finishGameplays", gameplay], done[str(gameplay)], gate.PROP_INT)
        rank = {"sparrowRacingRank": order.index(me) + 1} if me.seconds else {}
        session.season.won(gameplay, me.seconds or math.inf, **rank)
        if 120161 in session.handbook.told:
            session.handbook.check()
        session.strikes.state(0, strikes.IDLE)
        session.set_props(self.data, {"isFinish": 1})
        self.go_to(OVER)

    def result(self, racer):
        info = self.info(racer)
        return {117: racer.seconds, 218: 0, **{name: info[name] for name in (
            "uid", "name", "roleID", "camp", "vehicleID", "plaqueID", "roleDressID", "guildBriefName", "itemHitCnt1", "itemHitCnt2", "skinColor",
            "stickersData", "vehicleStickersData")}, "isRobot": racer.level is not None, "curRankTitle": {},
            "roleSettleEmoteSlots": self.session.wardrobe.result_emotes(racer.role) if racer.level is None else {},
            "entryTypeDict": {}, "weapons": {}}

    def tick(self, now):
        """Ten times a second."""
        if self.plan and now >= self.until:
            self.until = now + next(self.plan, math.inf)
        for job in [job for job in self.later if job[0] <= now]:
            self.later.remove(job)
            _, what, args = job
            what(*args)
        if self.mines or self.snow:
            self.hazards(now)


class Handlers:
    """The client's calls about a race, for GateSession."""
    def race_ready(self, eid, *rest):
        """The player has chosen his Sparrow."""
        self.race.ready = True

    def cs_AvatarTrigger(self, eid, *rest):
        """The player drives through a checkpoint."""
        if (key := self.race.things.get(eid)) in self.race.points:
            self.race.passes(self.race.racers[self.avatar_id], self.race.points[key])

    def cs_SparrowRace__UpdateRobotRebornPoint(self, eid, number, *rest):
        if eid in self.race.racers and self.race.level:
            self.race.passes(self.race.racers[eid], number)

    def cs_SparrowRace__ChangeRobotVehicleConfig(self, eid, on, why, *rest):
        """A bot wants to use his nitro, or drives over a belt."""
        bot = self.race.racers.get(eid)
        if bot and bot.level is not None:
            self.race.configure(bot, on, why)

    def cs_SparrowRace__PassFuncPoint(self, eid, key, *rest):
        if self.race.data:
            self.race.point(key)

    def cs_SparrowRace__PassAccelerateBelt(self, eid, key, *rest):
        if self.race.data:
            self.race.boost(key)

    def cs_SparrowRace__PerfectStart(self, eid, *rest):
        if self.race.data:
            self.race.fill("perfectStart")

    def cs_SparrowRace__PerfectConnerFail(self, eid, *rest):
        """He has touched the wall in a corner."""
        if self.race.data:
            self.race.out()

    def cs_SparrowRace__FlyInAir(self, eid, on, *rest):
        if self.race.data:
            self.race.fly(on)

    def cs_SparrowRace__ResetRoute(self, eid, *rest):
        if self.race.data:
            self.race.reset()

    def cs_SparrowRace__ExitLaunchStart(self, eid, *rest):
        self.set_props(self.avatar_id, {"SparrowRace_launchStart": 0})

    def cs_OnPickUp(self, eid, who, number, *rest):
        if eid in self.race.snow and who.encode() == self.avatar_id:
            self.race.pick_snow(eid, time.monotonic())
        elif (key := self.race.things.get(eid)) and self.race.level.things[key]["Type"] == "NitrogenBottleGroup":
            self.race.pick(eid, who, number)


setattr(Handlers, "cs_#1471176202", Handlers.race_ready)  # we have no name for it: method id 1471176202
