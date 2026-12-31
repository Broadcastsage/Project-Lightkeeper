"""Quest steps in which the player has to stay at a point until something is done (docs/quests.md). Their level script has an OccupyPointPVE for
each. TaskOccupy names it; in the camp 630013 Glimmersteel is loaded there, and the second one stops at half until the boss is dead: that is the
step between."""
import asyncio
import math
import random
import time

import contracts
import fights
import missions
import seen
import steps

POINT = "OccupyPointPVE"
READY = 2  # Status_state
HALF = 0.5
HOLD = 12.0  # seconds to hold a point; ours
LOOK, HIGH = 0.1, 5.0  # seconds; metres
# (quest, idx of the step) -> (level script, name of the point, how much of it is done before, and after)
POINTS = {
    (630013, 8): ("Camp_CabalStrike4_Common", "占领点1", 0.0, 1.0),
    (630013, 13): ("Camp_CabalStrike4_Common", "占领点2", 0.0, HALF),  # "the capture brings the boss"
    (630013, 11): ("Camp_CabalStrike4_Common", "占领点2", HALF, 1.0),
}
LONG = 30.0  # seconds to hold a point that is attacked; ours
# Steps that only wait for a signal: a fight around such a point (level script, name of the point, who attacks and in which waves).
# "Protect the Ghost until the power is back", "hold the control room for Kris", "wait until Parrot has cracked the gate"
GUARDS = {
    (20403, 17): ("TristerSubQuest01B", "中枢占领点-中心", "Fallen", ["^中枢刷怪集合/0", "^中枢刷怪集合/1", "^中枢刷怪集合/3", "^中枢刷怪集合/5", "^中枢刷怪集合/[67]"]),
    (20704, 9): ("FinnalaQuest03", "防守占领点-主要", "Cabal", ["^防守.*波1", "^防守.*波2", "^防守.*波3", "^防守.*波4", "^防守.*波5"]),
    (210406, 17): ("MaruQuest03", "通用PVE占领点", "Cabal", ["守点刷怪第一波", "守点刷怪第二波", "守点间奏", "守点刷怪第三波"]),
}
# (quest, idx of a TaskOccupy) -> (who lives there, or None: as the map says; the names of the groups that attack, wave by wave). The names say
# that they belong to the point; when each comes is ours. The others of these steps have nobody
ATTACKS = {
    (10168, 48): ("Fallen", ["中枢刷怪-近点", "中枢刷怪-狙击", "中枢刷怪-自爆", "中枢原型-队长"]),
    (20103, 4): ("Fallen", ["^第一波/", "^第二波/", "^第三波/"]),
    (20104, 7): (None, ["城区守点-第1批", "城区守点-第2批"]),
    (20424, 504): ("Fallen", ["5-3_守点前增援", "5-4_守点战斗1"]),
    (20424, 5060): ("Fallen", ["5-4_守点战斗间隔", "5-4_守点战斗2"]),
    (20904, 16): ("Cabal", ["守点进攻-(刀哥|火枪)", "守点进攻-(狗|狙击)"]),
    (630003, 12): (None, ["开阔地敌人", "/内部"]),
    (630004, 12): (None, ["开阔地敌人"]),
}


def place(session, script, key, thing, before=0.0):
    """A capture circle shared by quest steps and public events."""
    return session.create_in_space(POINT, {
        "belongEtsName": script, "entityKey": key, "instanceID": key, "createTime": time.time(), "Status_state": READY,
        "rotation": thing["Edit"].get("localDirection") or [0.0, 0.0, 0.0], "Interact_num": 1, "Interact_cfgs": [], "prefabShaderDataList": [],
        **contracts.empty(thing["Property"]), "CProgress_point": 100.0 * before, "CProgress_refreshTime": time.time(),
        "GuideUI_template": "Occupation", "GuideUI_avatars": [session.avatar_id.decode()], "GuideUI_offset": [0, 1.0, 0],
        "GuideUI_style": -1, "GuideUI_visible": 1, "GuideUI_stamp": time.time()}, missions.place(thing))


def cart(session, script, number):
    """A loaded Glimmersteel cart. Use the vehicle's route without requiring a rider."""
    import lifts
    things = {key: {**thing, "script": script} for key, thing in steps.level(script).items()}
    for key, thing in things.items():
        if thing["Type"] != "MovingVehicleEntity" or fights.name(thing) != f"移动载具{number}":
            continue
        points, speed = lifts.stops(thing)
        if not thing["Property"].get("charid") or not speed or len(points) < 2:
            return
        fleet = session.platforms
        vehicle = fleet.put(things, key, "cart", [points[0], points[-1]], len(fleet.all) + 1)
        vehicle.speed = min(speed, 12.0)
        return vehicle, points[1:], sum(map(math.dist, points, points[1:])) / vehicle.speed


class Hold(steps.Step):
    truck = None  # entity, route and travel time for a Glimmersteel cart
    point, before, goal, seconds = None, 0.0, 1.0, HOLD

    def where(self):
        """The level script and the key of the point, or None."""
        script, name, self.before, self.goal = POINTS[self.quest, self.param["idx"]]
        return script, next((key for key, thing in steps.level(script).items() if thing["Type"] == POINT and fights.name(thing) == name), None)

    def begin(self):
        script, key = self.where()
        thing = steps.level(script).get(key) if script else None
        if not thing or thing["Type"] != POINT:  # no level script (runtime/levels)
            return super().begin()
        eid = place(self.session, script, key, thing, self.before)
        self.quests.made.setdefault(self.quest, []).append(eid)
        if self.quest == 630013:
            self.truck = cart(self.session, script, 1 if self.param["idx"] == 8 else 2)
        self.point = contracts.Point(self, eid, missions.place(thing), self.seconds)
        self.point.held = self.before * self.seconds
        self.look()

    def leave(self):
        super().leave()
        if not self.truck:
            return
        vehicle, way, duration = self.truck
        self.truck = None
        fleet = self.session.platforms

        def remove():
            if fleet.all.get(vehicle.eid) is vehicle:
                del fleet.all[vehicle.eid]
                fleet.session.remove_entity(vehicle.eid)

        if not self.ended or self.goal < 1.0:
            return remove()
        if fleet.all.get(vehicle.eid) is vehicle:
            fleet.send(vehicle, 1, time.monotonic(), way)
            asyncio.get_running_loop().call_later(duration + 2, remove)

    def near(self, spot=None, radius=None):
        """Also for contracts.Point."""
        if spot is None:
            return super().near()
        x, y, z = self.session.position
        return math.hypot(x - spot[0], z - spot[2]) < radius and abs(y - spot[1]) < HIGH

    def share(self, now):
        """How much of it is done, 0 to 1."""
        point = self.point
        return min(1.0, (point.held + (now - point.since if point.since is not None else 0.0)) / point.seconds)

    def look(self):
        now = time.monotonic()
        if self.point.tick(now) or self.share(now) >= self.goal:
            return self.done()
        self.come(self.share(now))
        self.later(LOOK, self.look)

    def come(self, share):
        """So much is done now."""


class Occupy(Hold, steps.Hold):
    """TaskOccupy, as in steps.py if there is no level script. Who attacks comes as the player gets on: that is ours. Those who are left when he has it stay."""
    race, soldiers, wave = steps.Fight.race, steps.Fight.soldiers, 0.0

    def where(self):
        target = self.param.get("target") or {}
        self.goal = (self.param.get("occupyDegree") or 100) / 100
        return target.get("name"), next(iter(target.get("entity") or []), None)

    def attack(self):
        return ATTACKS.get((self.quest, self.param.get("idx")), (None, ()))

    def begin(self):
        race, stages = self.attack()
        script, _ = self.where()
        self.to_come = fights.groups(steps.level(script), stages) if stages else []  # [(wave, key, entity)]
        self.who, self.waves = race or self.race(), len(stages)
        if self.to_come:
            self.seconds = max(LONG, self.wave * len(stages))
        super().begin()

    def come(self, share):
        if int(100 * share) != self.degree:
            self.degree = int(100 * share)
            self.tell()
        if not self.point.held and self.point.since is None:  # nobody comes before he has been there
            return
        for each in [each for each in self.to_come if each[0] <= share * self.waves]:
            self.to_come.remove(each)
            _, key, thing = each
            prefabs = seen.crew(key) or fights.prefabs(self.who, thing) or self.soldiers(self.who, key, {"entityType": thing["Type"]})
            self.crowds.append(self.session.enemies.come(None, prefabs, fights.place(thing), random.uniform(-math.pi, math.pi), None, {}))

    def custom(self):
        return {"TaskOccupy_degree": self.degree}


class Guard(Occupy):
    """A fight around a point: it is over when the player has held it, not when everybody is dead."""
    wave = 12.0  # seconds for each wave; ours

    def where(self):
        script, name = GUARDS[self.quest, self.param["idx"]][:2]
        return script, next((key for key, thing in steps.level(script).items() if thing["Type"] == POINT and fights.name(thing) == name), None)

    def attack(self):
        return GUARDS[self.quest, self.param["idx"]][2:]

    def custom(self):
        return {}


steps.OWN.update({**dict.fromkeys(POINTS, Hold), **dict.fromkeys(GUARDS, Guard)})
steps.KINDS["TaskOccupy"] = Occupy
