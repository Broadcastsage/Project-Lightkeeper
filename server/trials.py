"""What is special about the Prime Anomalies of Shifting Gates (docs/shifting_gates.md). The level script S2_Trove_play has a folder for each boss
with what belongs to his fight, but not when it happens: the live server knew that. Here it begins when he has lost some of his health. Then
nothing hurts most of them until the player has done something."""
import asyncio
import functools
import math
import random
import time

import contracts
import missions
import surprises

FOLDERS = {"欧哥": None, "队长": "A1AAA区火箭井", "蜘蛛": "A2区域蜘蛛坦克", "九头蛇": "A3区域九头蛇", "死灵": "B2区死灵", "女妖": "B3BBB区女妖",
           "魔眼": "C1CCC区下水道魔眼", "女巫": "C2区三元素盾女巫", "米诺陶": "C3CCC区米诺陶"}  # as in anomaly.BOSSES -> the folder
READY, COMES, ACTIVE, BROKEN = 0, 4, 2, 3  # Status_state (UConst.SceneEntityStatus): NONE, PRE_ACTIVE, ACTIVE, BROKEN
NOTHING, LENS = "s3127", "s5251"  # models (BaseModel): one without anything to see, and "Trove - Minotaur Boss - Vex lens"
HOLD = 6.0  # seconds to hold a point of the Shrieker; ours
RAYS = 40  # hits with the arc skull until the shield of the Hydra is gone; ours
WARNED, SWEEPS, STILL, TOUCH = 2.0, 5.0, 2.0, 0.2  # The rays of the Captain: seconds that one sees where they will be, that they are there, and
# between two; how much of his health one costs who touches them. Ours: the prefab says 2,000, which is most of what a player has
SNARES, PULL, LONG, CATCH, SQUEEZE = 4, 3.0, 6.0, 2.5, 0.05  # The traps of the Wizard: so many at a time; seconds that one pulls (inhalationTime)
# and that it holds him at most; metres; how much of his health a second in it costs. Ours but for the pulling


@functools.lru_cache(None)
def folder(place, name):
    """What is in a folder of the level script, and in the folders in it: {key: name of the thing}"""
    things = missions.script(place)

    def inside(key):
        while key in things:
            key = things[key]["Edit"].get("parent")
            if things.get(key, {}).get("Edit", {}).get("editName") == name:
                return True
        return False
    return {key: thing["Edit"].get("editName") or "" for key, thing in things.items() if inside(key)}


class Trial:
    """What is special about the fight with one boss. anomaly: that fight (anomaly.Fight). All who are there see the same things of it, but each client
    has entities of its own (copies)."""
    AT = 0.6,  # when something happens: so much of his health is left; ours

    def __init__(self, anomaly):
        self.anomaly = anomaly
        self.script = missions.script(self.trove.map)
        area = FOLDERS[anomaly.name]
        self.known = folder(self.trove.map, area) if area else {}
        self.left, self.there, self.foes = [*self.AT], {}, {}  # there: key -> its properties; foes: entity of an enemy -> its key
        self.copies, self.arms = {}, []  # session -> {key: entity}; keys of the weapons that lie there, one for each player
        self.groups = []  # all who have come

    @property
    def session(self):
        """Who has the fight now."""
        return self.anomaly.session

    @property
    def trove(self):
        return self.anomaly.trove

    @property
    def boss(self):
        return self.anomaly.boss

    # ---- things and enemies of the level script ----
    def keys(self, start, kind=None):
        """The things whose names begin like this, in the order of their names."""
        return sorted((key for key, name in self.known.items() if name.startswith(start) and kind in (None, self.script[key]["Type"])),
                      key=self.known.get)

    def spot(self, key):
        return tuple(missions.place(self.script[key]))

    def make(self, key, **props):
        self.there[key] = props
        for session in self.anomaly.sessions:
            self.put(session, key)

    def put(self, session, key):
        thing = self.script[key]
        self.copies.setdefault(session, {})[key] = session.create_in_space(
            thing["Type"], {**missions.ids(self.script, key), **self.there[key]}, missions.place(thing))

    def set(self, key, props):
        self.there[key].update(props)
        for session, those in self.copies.items():
            if key in those:
                session.set_props(those[key], props)

    def gone(self, *keys):
        for key in keys:
            self.there.pop(key, None)
            for session, those in self.copies.items():
                if key in those:
                    session.remove_entity(those.pop(key))

    def key(self, eid):
        """Which thing it is, whoever's client has it."""
        return next((key for those in self.copies.values() for key, one in those.items() if eid and one == eid), None)

    def lay(self, key):
        """A weapon lies there, for everybody."""
        self.arms.append(key)
        for session in self.anomaly.sessions:
            session.trove.surprises.lay(key)

    def join(self, session):
        """Somebody comes: he gets everything as it is now."""
        if session not in self.copies:
            self.copies[session] = {}
            for key in self.there:
                self.put(session, key)
            for key in self.arms:
                session.trove.surprises.lay(key)

    def leaves(self, session):
        """Somebody goes, and others go on."""
        for eid in self.copies.pop(session, {}).values():
            session.remove_entity(eid)
        session.trove.surprises.tidy()

    def foe(self, key, prefab=None):
        """An enemy comes whom the player has to beat. key: where; prefab: if the level script does not say who."""
        turn = math.radians(missions.turn(self.script, self.script[key]))
        prefab = prefab or self.script[key]["PrefabID"]
        self.come([prefab], key, turn, missions.ids(self.script, key))
        self.foes[self.groups[-1].members[0].eid] = key

    def crowd(self, key, prefab, number):
        """A few more, whom he does not have to beat."""
        self.come([prefab] * number, key, 0.0, {})

    def come(self, prefabs, key, turn, props):
        self.groups.append(self.session.enemies.come("anomaly", prefabs, self.spot(key), turn, None, props))
        if self.trove.shared:
            self.session.camps.share(self.groups[-1], "anomaly")

    def nearest(self, key, others):
        return min(others, key=lambda other: math.dist(self.spot(other), self.spot(key)))

    def ward(self, on):
        """Whether nothing hurts the boss."""
        self.session.strikes.protect(self.boss, on)

    # ---- the course ----
    def tick(self, now):
        """now: time.monotonic(). The fight is on."""
        health = self.session.monsters.get(self.boss.eid, 0) / self.session.full[self.boss.eid]
        if self.left and health <= self.left[0]:
            self.left.pop(0)
            self.happens()

    def happens(self):
        """He has lost so much health."""

    def killed(self, enemy):
        """One of those who have come is dead."""
        key = self.foes.pop(enemy.eid, None)
        if key is not None:
            self.beaten(key)
        return key is not None

    def beaten(self, key):
        if not self.foes:
            self.ward(False)

    def hit(self, eid, who):
        """Whether a player has hit a thing of the fight."""
        return False

    def finish(self):
        """The boss is dead, or the match is over."""
        self.gone(*[*self.there])
        self.foes = {}
        for group in self.groups:
            owner = group.owner or self.session
            if group in owner.enemies.groups:
                owner.trove.remove(group)
        self.groups = []


class TimedWard(Trial):
    """Solo rule for an arena without reachable throwables. The boss keeps attacking."""
    SECONDS = 4.0
    until = None

    def tick(self, now):
        if self.until is not None:
            if now >= self.until:
                self.finish()
            return
        hp = self.session.monsters.get(self.boss.eid, 0)
        if self.left and 0 < hp <= self.left[0] * self.session.full[self.boss.eid]:
            self.left.clear()
            self.until = now + self.SECONDS
            self.ward(True)

    def finish(self):
        if self.until is not None:
            self.until = None
            self.ward(False)


class Harpy(Trial):
    """Four Minotaurs under domes of the Void come, and keep her safe."""
    def happens(self):
        self.ward(True)
        for key in self.keys("迷宫守卫", "Monster"):
            self.foe(key)
            self.make(self.nearest(key, self.keys("虚空护罩")))
        for key in self.keys("特效管理器", "AttachEffectMgrEntity"):
            self.make(key)

    def beaten(self, key):
        self.gone(self.nearest(key, self.keys("虚空护罩")))
        self.gone(*(other for other in self.keys("特效管理器", "AttachEffectMgrEntity") if any(
            data["Property"].get("selectEntityKey") == key for data in self.script[other]["Property"].get("attachEffectDataList", []))))
        super().beaten(key)


class Wizard(Trial):
    """Three phantoms, one of each element, feed the crystal above her. And there are traps on the ground, which hold a player."""
    CROWD = "Common_Hive_Thrall_Cursed_Normal", 2  # who comes from the left, the right and the middle; ours
    AT = 0.6, 0.3

    def __init__(self, anomaly):
        super().__init__(anomaly)
        self.next, self.caught = 0.0, {}  # caught: key of a trap -> [who is in it, since when, when it hurts him again]

    def part(self, element, what):
        return next(key for key in self.keys("C区 - 女巫Boss - " + element) if self.known[key].endswith(what))

    def happens(self):
        if self.left:
            self.ward(True)
            self.gone(*self.keys("C区 - 女巫Boss - 水晶破碎"))
            for key in self.keys("C区 - 女巫Boss - 大水晶"):
                self.make(key)
            for key in self.keys("C区 - 巫师幻影", "Monster"):
                self.foe(key)
                element = self.known[key].split(" - ")[-1]
                for what in ("舍利子", "连线"):
                    self.make(self.part(element, what))
        else:
            for name in ("左", "右", "中"):
                for key in self.keys(name, "BatchSpawn")[:1]:
                    self.crowd(key, *self.CROWD)

    def beaten(self, key):
        element = self.known[key].split(" - ")[-1]
        self.gone(self.part(element, "舍利子"), self.part(element, "连线"))
        super().beaten(key)
        if not self.foes:
            self.gone(*self.keys("C区 - 女巫Boss - 大水晶"))
            for shards in self.keys("C区 - 女巫Boss - 水晶破碎"):
                self.make(shards)

    def tick(self, now):
        super().tick(now)
        traps = self.keys("邪魔族陷阱", "HiveTrap")
        if now >= self.next and not self.caught:
            self.next = now + 3 * LONG
            self.gone(*traps)
            for key in random.sample([key for key in traps if not any(
                    one.trove.near(self.spot(key), CATCH + 1.0) for one in self.anomaly.sessions)], SNARES):
                self.make(key, charid=NOTHING, Status_state=READY, maxhp=100.0, hp=100.0, camp=3)
        for key, (who, since, hurts) in [*self.caught.items()]:
            if now > since + LONG or who not in self.anomaly.sessions:
                self.free(key)
            elif now >= hurts:
                self.caught[key][2] = now + 1.0
                who.trove.surprises.hurt(0.0, SQUEEZE)
        for who in self.anomaly.sessions:
            if not any(one is who for one, *_ in self.caught.values()):
                for key in traps:
                    if key in self.there and key not in self.caught and who.trove.near(self.spot(key), CATCH):
                        self.caught[key] = [who, now, now + PULL]
                        self.set(key, {"Status_state": ACTIVE, "trapAvatarID": who.avatar_id.decode()})
                        break

    def free(self, key):
        del self.caught[key]
        self.set(key, {"Status_state": BROKEN, "trapAvatarID": ""})
        del self.there[key]
        for session, those in self.copies.items():
            if key in those:
                asyncio.get_running_loop().call_later(2.0, session.remove_entity, those.pop(key))

    def hit(self, eid, who):
        key = self.key(eid)
        if key in self.caught:
            self.free(key)
            return True
        return False


class Point(contracts.Point):
    """A point that several players hold together, whoever's fireteam they are of; that is ours."""
    def __init__(self, trial, key):
        self.trial, self.key = trial, key
        super().__init__(trial.trove, None, trial.spot(key), HOLD, self)

    def standing(self):
        return [one for one in self.trial.anomaly.sessions if not one.combat.dead]

    def say(self, props):
        self.trial.set(self.key, props)

    def change(self, what, value):
        listed = self.trial.there[self.key]["entityIDList"]
        listed.pop(value) if what == "list_pop" else listed.append(value)
        for session, those in self.trial.copies.items():
            getattr(session, what)(those[self.key], "entityIDList", value)


class Shrieker(Trial):
    """He has to be cut off: three points to hold, each with a ray to him. Others come to every one."""
    CROWD = "Common_Hive_Acolyte_Shredder_Normal", 2

    def __init__(self, anomaly):
        super().__init__(anomaly)
        self.points = {}  # key -> contracts.Point

    def happens(self):
        self.ward(True)
        for key in [key for side in "左中右" for key in self.keys(side + "-", "OccupyPointPVE")]:
            self.make(key, **contracts.empty(self.script[key]["Property"]))
            self.points[key] = Point(self, key)
            for ray in self.rays(key):
                self.make(ray)
            for place in self.keys("刷怪笼" + self.known[key][0], "BatchSpawn")[:1]:
                self.crowd(place, *self.CROWD)

    def rays(self, key):
        return [other for other in self.keys("连线特效管理器") if self.script[other]["Edit"].get("parent") == key]

    def tick(self, now):
        super().tick(now)
        for key, point in [*self.points.items()]:
            if point.tick(now):
                del self.points[key]
                self.gone(key, *self.rays(key))
                if not self.points:
                    self.ward(False)


class Hydra(Trial):
    """Only the ray of an arc skull breaks her shield. A Cyclops has one on each of three platforms."""
    def __init__(self, anomaly):
        super().__init__(anomaly)
        self.rays = None  # hits until the shield is gone

    def happens(self):
        self.ward(True)
        self.rays = RAYS
        for key in self.keys("场景模型特效", "SceneModelEffect"):
            self.make(key, charid=self.script[key]["Property"]["charid"])
        for key in self.keys("独眼巨人", "Monster"):
            self.foe(key)

    def beaten(self, key):
        self.lay(self.nearest(key, self.keys("电弧颅骨")))

    def hit(self, eid, who):
        arms = who.trove.surprises
        if self.rays and eid == self.boss.eid and arms.form == surprises.ARMS["LaserPrism"][0] and arms.carried:
            self.rays -= 1
            if not self.rays:
                self.ward(False)
        return False


class Minotaur(Trial):
    """Six lenses keep him safe. They can be shot. A Harpy of his own comes, too."""
    def happens(self):
        self.ward(True)
        for key in self.keys("Boss锁定特效") + self.keys("透镜", "Destructible"):
            known = self.script[key]["Property"]
            self.make(key, **({"charid": LENS, "Status_state": READY, "maxhp": 100.0, "hp": 100.0, "camp": 3, **{
                name: known[name] for name in (*contracts.SPHERE, "shapeOffset") if name in known}}
                if self.script[key]["Type"] == "Destructible" else {}))
        for key in self.keys("米诺陶Bo", "Monster"):
            self.foe(key)

    def beaten(self, key):
        pass

    def hit(self, eid, who):
        key = next((key for key in self.keys("透镜", "Destructible") if key == self.key(eid)), None)
        if key:
            self.set(key, {"hp": 0.0, "Status_state": BROKEN})
            self.gone(key)
            if not any(other in self.there for other in self.keys("透镜", "Destructible")):
                self.gone(*self.keys("Boss锁定特效"))
                self.ward(False)
        return key is not None


class Servitor(Trial):
    """It splits: four small ones come out of it."""
    SMALL = "Trove_Fallen_Void_Servitor_Normal"

    def happens(self):
        self.ward(True)
        for key in self.keys("魔眼Boss-分裂雷达"):
            self.foe(key, self.SMALL)


class Walker(Trial):
    """Shanks come twice. With the first ones there are rocket launchers above, a fan that carries one up, and lights that show where."""
    AT = 0.66, 0.33

    def happens(self):
        if self.left:
            for key in self.keys("单机风扇") + self.keys("警报灯"):
                self.make(key)
            for key in self.keys("场景模型特效", "SceneModelEffect"):
                self.make(key)
            for key in self.keys("raid1火箭筒"):
                self.lay(key)
        for key in [key for key in self.keys("堕落者侦察机", "Monster")
                    if self.known.get(self.script[key]["Edit"]["parent"], "").startswith("二阶段" if self.left else "三阶段")]:
            self.foe(key)

    def beaten(self, key):
        pass


class Captain(Trial):
    """Electric rays go through his arena, now at one height and now at another. The client says when the player touches one."""
    AT = 1.0,

    def __init__(self, anomaly):
        super().__init__(anomaly)
        self.turn, self.next, self.state, self.again = 0, 0.0, READY, {}  # again: session -> when a ray can hurt him once more

    def tick(self, now):
        super().tick(now)
        if now < self.next or self.left:
            return
        rays = [key for key in self.keys("堕落者电流陷阱", "GroupingRayTrap")
                if self.known.get(self.script[key]["Edit"]["parent"]) == f"管理员-陷阱{1 + self.turn % 2}"]
        if self.state == READY:
            for key in rays:
                self.make(key, sunshinePrefabID="FallenGroupRayTrapProto", Status_state=COMES)
            self.state, self.next = COMES, now + WARNED
        elif self.state == COMES:
            for key in rays:
                self.set(key, {"Status_state": ACTIVE})
            self.state, self.next = ACTIVE, now + SWEEPS
        else:
            self.gone(*rays)
            self.state, self.next, self.turn = READY, now + STILL, self.turn + 1

    def touched(self, eid, who):
        now = time.monotonic()
        if self.key(eid) and self.state == ACTIVE and now >= self.again.get(who, 0.0):  # the client says it several times
            self.again[who] = now + 1.0
            who.trove.surprises.hurt(0.0, TOUCH)


KINDS = {"欧哥": TimedWard, "队长": Captain, "蜘蛛": Walker, "九头蛇": Hydra, "死灵": Shrieker, "女妖": Harpy, "魔眼": Servitor, "女巫": Wizard, "米诺陶": Minotaur}
