"""The public events of the destinations (issue #368, docs/publicevents.md): one in each area. It is announced, then a flag stands there, and who
uses it starts the event. PublicEventData says where and how long, the level script of that name who comes and where the chests are.
What the live server did beyond that is not known: see "Different from live" in the notes."""
import functools
import math
import re
import time

import combat
import fights
import frontlines
import gate
import hive
import servitor
import steps
import strikes

TYPE = 31  # ActivityRuleData.gameplayType
UNLOCKED = 80116  # Const.DestinationGameplayConditionID.PUBLIC_EVENT: chapter 4 of the story
NOT_ACTIVE, ACTIVE, BROKEN, PRE_ACTIVE = 1, 2, 3, 4  # Status_state (UConst.SceneEntityStatus)
NONE, PRE_JOIN, JOINED = range(3)  # UConst.PublicEventJoinStatus
# The flag, as it is in the level scripts of the Red Sea Rift (PE_control_Human and others). BaseModel s4032: 公开事件旗帜
FLAG = {"charid": "s4032", "flagShowMaterial": "sm70182", "flagHideMaterial": "sm70181", "fadeFlagEffect": "e31868", "flagAudioID": 200079}
STANDS, TAKEN = "e19202", "e19203"  # its effects (BaseModel). The model does not show here, we do not know why (docs/publicevents.md)
SPHERE = 1  # Const.RIGIDBODY_SHAPE_SPHERE
PIN, PIN_TYPE = 2, "pinType"  # UConst.MapPinType.PIN_TYPE_PUBLIC_EVENT, MapPinParam
CHAIN, SPACE, BRANCH, OPEN, POSITION, HERO = range(1, 7)  # UConst.PublicEventMapInfo: what the map knows about it
# The rest is ours
FIRST, AGAIN = 30.0, 240.0  # seconds until the flag: after somebody has come to the area, and after the event before
RANGE, NEAR = 80.0, 90.0  # metres: who takes part; who hears of it (both from the same level scripts, 150 in one of them)
LEAVE = 10.0  # seconds that he can be away
MOST_WAVES, FEW = 6, 6
HEROIC = 0.5  # it becomes heroic for whoever has won with so much of the time left
STAYS = 90.0  # seconds that the chest stays there
HEROES, ODD, BOSS = re.compile("英雄|Hero|^H|^YX"), re.compile("example|删除|定制|机制|天线"), re.compile("Boss(_|$)")  # names of groups: only in the heroic form; not enemies of a wave
# The ring of those who take part. Without it the client never says that he has come (JoinPE)
RING = {"collisionFilterInfo": 24, "editAdvanced": False, "enableCCD": True, "enableGravity": False, "isTrigger": True, "justServer": False, "mass": 1.0,
        "motionType": "Fixed", "offset": [0.0, 0.0, 0.0], "passiveMode": True, "scale": [1.0, 1.0, 1.0], "shapeArgs": [RANGE] * 3, "shapePath": "",
        "shapeRotate": [0.0, 0.0, 0.0], "shapeType": SPHERE}
CHESTS = {"PE": "普通|^宝箱成功", "PE_HERO": r"英雄2|英雄宝箱成功1|宝箱-英雄$", "PE_HERO_EXTRA": "附加|英雄宝箱成功2", "fail": "失败|超时"}


def events():
    """{space: the row of its event}"""
    return {row["bubbleID"]: row for row in combat.table("PublicEventData").values()}


def destination(gameplay):
    """An event the player can visit by number, at its flag in the open world."""
    for space, row in events().items():
        if (row.get("gameplayID") == gameplay and row.get("pos") and str(space) in combat.table("SpaceData")
                and steps.level(row["eventID"]) and waves(row["eventID"])[0]):
            return row


def scripts():
    """Their level scripts, for DRGATE_LEVELS (enemies.py)."""
    return sorted(row["eventID"] for row in events().values())


@functools.lru_cache(None)
def waves(script):
    """([waves], [those of the heroic form]), each [(prefabs, place)]: the groups that lie together in the script, by the numbers in their names."""
    things, found = steps.level(script), {}
    races = [race for thing in things.values() for race in frontlines.SQUADS if f"_{race}_" in (thing.get("PrefabID") or "")]
    race = max(sorted(set(races)), key=races.count, default="Fallen")  # the one that most of those with a name have
    for key, thing in things.items():
        name = fights.name(thing)
        above = fights.name(things[thing["Edit"]["parent"]]) if thing["Edit"].get("parent") in things else ""
        if thing["Type"] not in ("Monster", "BatchSpawn") or ODD.search(name + above) or fights.caged(things, thing):
            continue
        if prefabs := frontlines.crew(key, thing, race):
            boss = thing["Type"] == "Monster" and bool(BOSS.search(thing.get("PrefabID") or ""))
            number = re.search(r"\d+", name if name[0].isdigit() else above) or re.search(r"\d+", name)
            hero = bool(HEROES.search(name) or HEROES.search(above))
            found.setdefault((hero, boss, int(number[0]) if number else 0, above), []).append((prefabs, fights.place(thing)))
    usual, hero, boss = [], [], []
    for (heroic, last, _, _), groups in sorted(found.items(), key=lambda one: one[0]):
        wave = []
        for prefabs, place in groups[:1] if last else groups:
            if not wave or sum(len(group[0]) for group in wave) + len(prefabs) <= frontlines.CROWD:
                wave.append((prefabs, place))
        kind = boss if last else hero if heroic else usual
        if kind is not boss and kind and sum(len(group[0]) for group in kind[-1] + wave) <= FEW:  # small ones come together
            kind[-1] += wave
        else:
            kind.append(wave)
    step = max(1, len(usual) / MOST_WAVES)
    return [usual[int(i * step)] for i in range(min(len(usual), MOST_WAVES))] + boss[:1], hero[:2]


def way(row):
    """How far it goes: the place of the flag and those where enemies come. In the robbery (Gold_Robbery_NEW) they are up to 200 metres from the flag."""
    return [row["pos"], *(place for form in waves(row["eventID"]) for wave in form for _, place in wave)]


def chest(script, kind):
    return next(((key, thing) for key, thing in steps.level(script).items()
                 if thing["Type"] == frontlines.CHEST and re.search(CHESTS[kind], fights.name(thing))), None)


CORE_NODE = "publicDrill"
NO_MORE = "TID_Reward_PY_FocusBoxReward9"  # what the client says itself at such a chest (SceneTreasureBox)
PUBLIC = 1  # TaskTypeEnum.PublicEventTask
CORE_RADIUS, DRILL_RADIUS = 4.0, 6.0  # metres, allow room for the generator casing


def drill(script):
    """Two heroic charges and the drill's generator. The balls are parked above the map.
    Put one by each of the first two patrols so that a player on foot can reach them."""
    if script != "PE_Cabal":
        return
    things = steps.level(script)
    balls = [x for x in things.values() if x.get("PrefabID") == "CabalPEBall" and fights.name(x).startswith("H")]
    sockets = [x for x in things.values() if x["Type"] == "InteractSubmitorEntity"]
    patrols = waves(script)[0][:2]
    if len(balls) == 2 and len(sockets) == 1 and len(patrols) == 2 and all(patrols):
        return Cores([wave[0][1] for wave in patrols], fights.place(sockets[0]), balls[0]["Property"]["charid"])


class Cores:
    """One charge per carrier. A lost charge goes back to its patrol."""
    def __init__(self, spots, socket, model):
        self.spots, self.socket, self.model = spots, socket, model
        self.carriers, self.delivered = {}, set()

    def tick(self, one):
        session = one.session
        if not one.takes_part() or session.combat.dead:
            self.carriers.pop(one, None)
            one.mark_cores()
            return
        if one in self.carriers:
            if math.dist(session.position, self.socket) <= DRILL_RADIUS:
                self.delivered.add(self.carriers.pop(one))
        else:
            for index, spot in enumerate(self.spots):
                if (index not in self.delivered and index not in self.carriers.values()
                        and math.dist(session.position, spot) <= CORE_RADIUS):
                    self.carriers[one] = index
                    break
        if len(self.delivered) == 2:
            one.mark_cores()
        elif one in self.carriers:
            one.mark_cores("Bring the core to the drill.", [self.socket], "s3127")
        else:
            free = [spot for i, spot in enumerate(self.spots) if i not in self.delivered and i not in self.carriers.values()]
            one.mark_cores("Collect a marked core for Heroic." if free else "Protect the core carriers.", free, self.model)


class Platforms:
    """The two named platforms at the BB3 drill site, shared by the participants."""
    def __init__(self, rocks):
        self.rocks = rocks
        self.claimed = set()

    def tick(self, one):
        import missions
        import prologue
        session = one.session
        if not one.takes_part():
            one.unmark()
            return
        for key, rock in self.rocks.items():
            spot = missions.place(rock)
            if key not in one.rocks:
                props = {name: rock["Property"][name] for name in prologue.ROCK_KNOWS if name in rock["Property"]}
                one.rocks[key] = session.create_in_space(missions.SINKING, {**missions.ids(self.rocks, key), **props}, spot)
            if key not in self.claimed and key not in one.lifts:
                ground = min((p for p in way(one.row) if abs(p[1] - one.row["pos"][1]) <= 2),
                             key=lambda p: math.dist(spot, p))
                props = {"charid": "s4850", "GuideUI_visible": 1, "GuideUI_style": 1,
                         "GuideUI_offset": [0, 1.5, 0], **strikes.usable(10028, 0, None)}
                one.lifts[key] = session.create_in_space("InteractEntity", props, ground), ground
            if session.arrived and not session.combat.dead and session.landed:
                x, y, z = session.position
                if 0 <= y - spot[1] <= 6 and math.hypot(x - spot[0], z - spot[2]) <= 4:
                    self.claimed.add(key)
        for key in self.claimed:
            if key in one.lifts:
                session.remove_entity(one.lifts.pop(key)[0])
        left = [spot for _, spot in one.lifts.values()]
        if left:
            one.mark("Use the lifts and land on both platforms.", left, "s3127", "Floating Platforms", len(self.claimed))
        else:
            one.mark()


def platforms(script):
    if script == "PE_BB3":
        import missions
        rocks = missions.sinking((script,))
        if len(rocks) == 2:
            return Platforms(rocks)


class Detonators:
    """At each detonator a capture circle. Keep one shared total even if several players stand there."""
    def __init__(self, sites, front):
        import holds
        self.sites, self.front = sites, front
        self.progress, self.claimed = {}, set()
        self.seconds, self.quiet = holds.HOLD, False  # quiet: somebody else shows the objective

    def standing(self):
        return [one.session for one in self.front.people if one.takes_part() and not one.session.combat.dead]

    def tick(self, one, now):
        import contracts
        import holds
        session = one.session
        if not one.takes_part():
            one.unmark()
            return
        for key, thing in self.sites.items():
            if key in self.claimed:
                if key in one.points:
                    session.remove_entity(one.points.pop(key).eid)
                continue
            if key not in one.points:
                point = one.points[key] = contracts.Point(one, holds.place(session, "PE1", key, thing),
                                                          fights.place(thing), self.seconds, self)
                point.held = self.progress.get(key, 0.0)
            point = one.points[key]
            if point.tick(now):
                self.claimed.add(key)
                session.remove_entity(one.points.pop(key).eid)
            else:
                elapsed = now - point.since if point.since is not None else 0
                self.progress[key] = max(self.progress.get(key, 0.0), point.held + elapsed)
        if self.quiet:
            return
        if one.points:
            one.mark("Hold the three detonators for Heroic.", title="Hive Detonators", count=len(self.claimed), total=len(self.sites))
        else:
            one.mark()


def detonators(script, front):
    if script == "PE1":
        things = steps.level(script)
        charges = [fights.place(t) for t in things.values() if t["Type"] == "DetonatorEntity"]
        sites = {key: t for key, t in things.items() if t["Type"] == "OccupyPointPVE"
                 and any(math.dist(fights.place(t), pos) < 1 for pos in charges)}
        if len(sites) == 3:
            return Detonators(sites, front)


class Targets:
    """A series of targets shared by the players at an event. Entity IDs belong to each client."""
    def __init__(self, script, groups, model, title, text):
        self.script, self.groups, self.model = script, groups, model
        self.title, self.text = title, text
        self.broken = set()
        self.total, self.quiet = sum(map(len, groups)), False  # quiet: somebody else shows the objective

    def tick(self, one):
        session = one.session
        if not one.takes_part():
            one.unmark()
            return
        for eid, key in list(one.targets.items()):
            if key in self.broken:
                del one.targets[eid]
                session.set_props(eid, {"hp": 0.0, "Status_state": fights.BROKEN})
                session.remove_entity(eid)
        if len(self.broken) == self.total:
            return self.quiet or one.mark()
        current = next(group for group in self.groups if not self.broken.issuperset(group))
        for key, thing in current.items():
            if key in self.broken or key in one.targets.values():
                continue
            props = {**fights.looks(self.script, thing), "charid": self.model, "createTime": time.time(),
                     "belongEtsName": self.script, "entityKey": key, "instanceID": key,
                     "rotation": thing["Edit"].get("localDirection") or [0.0, 0.0, 0.0],
                     "GuideUI_visible": 1, "GuideUI_style": 1, "GuideUI_offset": [0, 1.0, 0],
                     "maxhp": 1.0, "hp": 1.0, "camp": 3}
            pos = fights.place(thing)
            if self.script == "PEC1E4":
                # The mesh and hit shape sit off the tank's pivot. Align both with the guide.
                x, y, z = props["shapeOffset"]
                props["rotation"] = [0.0, 0.0, 0.0]
                props["GuideUI_offset"] = [x, y + 1.5, z]
                pos = [pos[0] - x, pos[1] - y, pos[2] - z]
            eid = session.create_in_space("Destructible", props, pos)
            one.targets[eid] = key
        if not self.quiet:
            one.mark(self.text, title=self.title, count=len(self.broken), total=self.total)


def targets(script):
    if script == "Gold_Robbery_NEW":
        things = steps.level(script)
        # The B tanks are on the way from the flag to the A tanks.
        groups = [{key: t for key, t in things.items() if t["Type"] == "GlimmerTank" and re.fullmatch(pattern, fights.name(t))}
                  for pattern in ("微光储存罐B[123]", "微光储存罐A[1234]")]
        if [len(group) for group in groups] == [3, 4]:
            return Targets(script, groups, "s4535", "Glimmer Robbery", "Break both groups of Glimmer tanks for Heroic.")
    if script == hive.SCRIPT:
        crystals = {key: t for key, t in steps.level(script).items() if t["Type"] == "CombatDestructible" and re.fullmatch(r"水晶\d+", fights.name(t))}
        return Targets(script, [crystals], fights.NOTHING, "", "") if crystals else None
    if script == "PEC1E4":
        things = steps.level(script)
        boss = next((t for t in things.values() if fights.name(t) == "强化魔眼Boss正式"), None)
        valves = {}
        if boss:
            # The tank rises from below the arena. Put the three active valves at combat height.
            for key, thing in things.items():
                if thing["Type"] == "DestructiblePad" and re.fullmatch("英雄目标[123]", fights.name(thing)):
                    pos = fights.place(thing)
                    pos[1] = fights.place(boss)[1] + 2.0
                    valves[key] = {**thing, "Property": {**thing["Property"], "position": pos}}
        if len(valves) == 3:
            return Targets(script, [valves], "s4426", "Ether Pumps", "Throw charges at the new shield. Destroy the 3 Ether pumps before it breaks for Heroic.")
    if script == "PE_Human":
        things = steps.level(script)
        groups = [{key: t for key, t in things.items() if t["Type"] == "Destructible" and re.fullmatch(pattern, fights.name(t))}
                  for pattern in ("透镜[ABC]", "锁血透镜[ABC]1")]
        if all(len(group) == 3 for group in groups):
            return Targets(script, groups, "s4332", "Vex Lenses", "Destroy both sets of lenses for Heroic.")


class Event(frontlines.Front):
    def __init__(self):
        super().__init__()
        self.cores = self.platforms = self.detonators = self.shooting = self.course = None
        self.state, self.hero = NOT_ACTIVE, False
        self.opens = self.ends = 0.0  # when the flag comes; when the time is over


class PublicEvents(frontlines.Fights):
    """That of the area that a session's player is in."""
    field, FRONT = "publicevents", Event
    state, hero, opens, ends = map(frontlines.shared, ("state", "hero", "opens", "ends"))

    def __init__(self, session):
        self.session = session
        self.clear()

    def clear(self):
        """Another place. The client drops what was there."""
        self.front = Event()
        self.row, self.eid = None, None
        self.away = 0.0  # since when he is away
        self.status, self.took = NONE, False  # took: he has been in the event that is going on
        self.sign = None  # the effect that shows where the flag is
        self.boxes = {}
        self.core_goal, self.markers, self.rocks, self.lifts = None, [], {}, {}
        self.followed = False  # whether his client shows the objective of the event
        self.points, self.targets = {}, {}
        self.truck = None

    def arrive(self):
        self.clear()
        row = events().get(self.session.spaceno)
        if self.session.dungeon or not row or not steps.level(row["eventID"]) or not self.session.conditions.unlocked(UNLOCKED):
            return
        self.row = row
        there = self.meet()
        self.front = there or Event()
        self.front.people.append(self)
        if there:  # he finds it as it is
            self.put(max(0.0, self.opens - time.time()))
            self.look()
            if self.state == ACTIVE:
                self.session.set_props(self.eid, {"openTime": self.opens})
        else:
            self.announce(FIRST)

    def takes_part(self):
        return self.status == JOINED

    def park(self):
        if self.truck:
            fleet = self.session.platforms
            if fleet.all.get(self.truck.eid) is self.truck:
                del fleet.all[self.truck.eid]
                self.session.remove_entity(self.truck.eid)
            self.truck = None

    def unmark(self):
        self.park()
        self.mark()
        for eid in self.rocks.values():
            self.session.remove_entity(eid)
        self.rocks.clear()
        for eid, _ in self.lifts.values():
            self.session.remove_entity(eid)
        self.lifts.clear()
        for point in self.points.values():
            self.session.remove_entity(point.eid)
        self.points.clear()
        for eid in self.targets:
            self.session.remove_entity(eid)
        self.targets.clear()

    def mark_cores(self, text=None, spots=(), model=None):
        self.mark(text, spots, model, "Cabal Drill", len(self.front.cores.delivered))

    def mark(self, text=None, spots=(), model=None, title="", count=0, total=2):
        goal = (text, tuple(spots), count) if text else None
        before, self.core_goal = self.core_goal, goal
        if goal == before:
            return
        if goal and before and goal[:2] == before[:2]:
            return strikes.progress(self.session, CORE_NODE, count, total)
        for eid in self.markers:
            self.session.remove_entity(eid)
        self.markers.clear()
        if text:
            if before:  # the client passes over another objective for one that it has already
                self.session.set_attr(self.session.avatar_id, ["Task_taskUIControlNodes", CORE_NODE], None)
            strikes.objective(self.session, CORE_NODE, title, text, count, total, total > 0, kind=PUBLIC)
            self.follow(True)
            for spot in spots:
                props = {"charid": model, "Interact_enable": 0, "GuideUI_visible": 1, "GuideUI_style": -1,
                         "GuideUI_avatars": [self.session.avatar_id.decode()], "GuideUI_enableAvatar": 1,
                         "GuideUI_template": "Occupation", "GuideUI_stamp": time.time(), "GuideUI_offset": [0, 1.5, 0]}
                self.markers.append(self.session.create_in_space("InteractEntity", props, spot))
        else:
            self.session.set_attr(self.session.avatar_id, ["Task_taskUIControlNodes", CORE_NODE], None)
            self.follow(False)

    def follow(self, on):
        """In the open world the client shows the objective of an event only if that is what the player follows. Otherwise it shows his quest."""
        if on != self.followed:
            self.session.set_props(self.session.avatar_id, {"Task_specialTopTask": PUBLIC * on})
            self.followed = on

    def heroic(self):
        self.hero = True
        for one in self.front.people:
            one.session.set_props(one.eid, {"isHero": True})
            one.pin()

    def give_up(self):
        if self.front.course:
            self.front.course.leave(self)
        if self.front.cores:
            self.front.cores.carriers.pop(self, None)
        self.unmark()
        self.status = NONE
        if not self.fighters():
            self.remove()

    def leave(self):
        """The enemies go with the last one who fights. For the others it is lost at once: who comes now must not find it without enemies, and win."""
        front = self.front
        super().leave()
        if front.state == ACTIVE and front.people and not front.people[0].fighters():
            front.people[0].over(False)

    # ---- what the client knows ----
    def announce(self, wait):
        """There will be one soon."""
        self.state, self.hero, self.opens = NOT_ACTIVE, False, time.time() + wait
        for one in self.front.people:
            one.status, one.took = NONE, False
            one.put(wait)

    def put(self, wait):
        self.eid = self.session.create_in_space("NewPublicEvent", {
            **FLAG, **strikes.usable(frontlines.OPEN, 0, None), "eventId": self.row["eventID"], "name": self.row["name"], "Status_state": self.state, "Interact_enable": self.state == PRE_ACTIVE,
            "readyTime": wait, "openTime": self.opens, "totalTime": float(self.row["totalTime"]), "isHero": self.hero, "radarType": SPHERE,
            "tipsRadarRadius": NEAR, "tipsRadarWidth": NEAR, "tipsRadarHeight": NEAR, "exitTime": LEAVE, "showTipsCD": LEAVE,
            "RigidBody_infoList": [dict(RING)]}, self.row["pos"])
        self.pin()

    def pin(self):
        """The mark on the map."""
        pins = {} if self.eid is None else {self.row["eventID"]: {
            PIN_TYPE: PIN, "Destination": self.row["destID"], "Position": self.row["pos"], "extraData": {1: {
                CHAIN: self.row["eventID"], SPACE: self.session.spaceno, BRANCH: 1, OPEN: self.opens, POSITION: self.row["pos"], HERO: self.hero}}}}
        self.session.entity_call("RadarMap.SyncPublicMapData", pins, eid=self.session.avatar_id)

    def become(self, state):
        self.state = state
        for one in self.front.people:
            one.look()
            one.session.set_props(one.eid, {"Status_state": state, "Interact_enable": state == PRE_ACTIVE})

    def look(self):
        if self.sign:
            self.session.remove_entity(self.sign)
        look = {PRE_ACTIVE: STANDS, ACTIVE: TAKEN}.get(self.state)
        self.sign = look and self.session.create_in_space("SceneModelEffect", {"charid": look, "createTime": time.time()}, self.row["pos"])

    def join(self, status):
        if status != self.status:
            self.status, self.took = status, self.took or status == JOINED
            self.session.set_props(self.session.avatar_id, {"PublicEvent_joinStatus": status})
            if status != JOINED:
                self.park()
            elif self.row["eventID"] == "Gold_Robbery_NEW":
                import lifts
                route = lifts.cart(self.session, self.row["eventID"], "移动载具", time.time() - self.opens)
                if route:
                    self.truck, way, _ = route
                    self.session.platforms.send(self.truck, 1, time.monotonic(), way)

    # ---- how it goes ----
    def cast(self, skill, number):
        if self.front.course:
            self.front.course.cast(self, skill, number)

    def flies(self, source, number):
        if self.front.course:
            self.front.course.flies(self, source, number)

    def hit(self, eid, bullet=None):
        if self.front.course and self.state == ACTIVE and self.takes_part() and self.front.course.hit(self, eid, bullet):
            return True
        if eid not in self.targets or self.state != ACTIVE or not self.takes_part() or self.session.combat.dead:
            return False
        shooting = self.front.course.targets if self.front.course else self.front.shooting
        shooting.broken.add(self.targets[eid])
        for one in self.front.people:
            if one.takes_part() and one.there():
                shooting.tick(one)
        return True

    def use(self, eid):
        """He takes the flag, or what is in a chest. Says whether it was one of them."""
        for key, (lift, ground) in self.lifts.items():
            if eid == lift and key not in self.front.platforms.claimed:
                if not self.takes_part() or self.session.combat.dead or math.dist(self.session.position, ground) > 5:
                    return False
                x, y, z = fights.place(self.front.platforms.rocks[key])
                self.session.teleport((x, y + 4, z))
                return True
        if self.front.course and self.front.course.used(self, eid):
            return True
        if eid in self.boxes:
            if self.session.rewards.used_up(self.boxes[eid][0]):
                self.session.entity_call("ShowTips", NO_MORE, {}, eid=self.session.avatar_id)
                return True
            kind, _ = self.boxes.pop(eid)
            self.session.set_props(eid, {"Status_state": strikes.OPENED})
            self.session.rewards.give(kind)
        elif eid is not None and eid == self.eid and self.state == PRE_ACTIVE:
            self.start()
        else:
            return False
        return True

    def start(self):
        self.opens = time.time()
        self.ends = self.opens + self.row["totalTime"]
        for one in self.front.people:
            one.session.set_props(one.eid, {"openTime": self.opens})
        self.become(ACTIVE)
        self.join(JOINED)
        self.front.cores = drill(self.row["eventID"])
        self.front.platforms = platforms(self.row["eventID"])
        self.front.detonators = detonators(self.row["eventID"], self.front)
        self.front.shooting = None if self.front.detonators else targets(self.row["eventID"])
        if self.front.shooting and self.row["eventID"] == servitor.SCRIPT and (found := servitor.plan()):
            self.front.course, self.front.shooting = servitor.Servitor(found, self.front, self.front.shooting), None
        if self.front.detonators and (found := hive.plan()) and (crystals := targets(hive.SCRIPT)):
            self.front.course, self.front.detonators = hive.Hive(found, self.front, self.front.detonators, crystals), None
        self.waiting = [] if self.front.course else [list(wave) for wave in waves(self.row["eventID"])[0]]
        self.session.log(f"public event: {self.row['eventID']}")

    def done(self):
        """Both cores or both platforms in the Rift. Elsewhere a fast clear triggers the heroic waves."""
        more = []
        cores = self.front.cores
        heroic = len(cores.delivered) == 2 if cores else self.ends - time.time() > HEROIC * self.row["totalTime"]
        if self.front.platforms:
            heroic = len(self.front.platforms.claimed) == 2
        if self.front.detonators:
            heroic = heroic or len(self.front.detonators.claimed) == 3
        if self.front.shooting:
            heroic = heroic or len(self.front.shooting.broken) == self.front.shooting.total
        if not self.hero and heroic:
            more = [list(wave) for wave in waves(self.row["eventID"])[1]]
            self.heroic()
        self.waiting = more
        if not more:
            self.over(True)

    def over(self, won):
        """Each of those who take part has chests of his own. When it is lost, also who was there and has gone."""
        elapsed, players = time.time() - self.opens, len(self.fighters())
        self.remove()
        for one in self.front.people if self.front.course else ():
            self.front.course.leave(one)
        self.front.cores = self.front.platforms = self.front.detonators = self.front.shooting = self.front.course = None
        for one in self.front.people:
            one.unmark()
            if one.status == JOINED or one.took and not won:
                one.earn(won, elapsed, players)
        self.become(BROKEN)
        for one in self.front.people:
            one.join(NONE)
            one.session.remove_entity(one.eid)
        self.announce(AGAIN)

    def earn(self, won, elapsed, players):
        row, ways = self.row, combat.table("GameplayRewardData").get(str(self.row["gameplayID"]), {})
        for kind in ["PE_HERO", "PE_HERO_EXTRA"] if won and self.hero else ["PE"]:
            way = ways.get(kind, {})
            prize = (way.get("default") or way.get("suc" if won else "fail") or {}).get("rewardID", row["rewardID"])
            self.treasure(kind if won else "fail", prize)
        if won:
            if not self.session.avatar.get("publicEventWon"):
                self.session.avatar["publicEventWon"] = True
                gate.DB.save()
                self.session.handbook.check()
            self.session.season.happened("PublicEventEnd", 1, destID=row["destID"], eventID=row["eventID"], isHero=int(self.hero), teamMemMinNum=players,
                                         useTime=elapsed, roleID=self.session.characters.role)

    def treasure(self, kind, prize):
        if not (found := chest(self.row["eventID"], kind)):
            self.session.rewards.give(prize)
            return
        key, thing = found
        eid = self.session.create_in_space(frontlines.CHEST, {
            "belongEtsName": self.row["eventID"], "entityKey": key, "charid": thing["Property"].get("charid"), "Status_state": strikes.CLOSED,
            "BornStatus_bornState": 2, **strikes.usable(frontlines.OPEN, 0, None)}, fights.place(thing))
        self.boxes[eid] = prize, time.monotonic() + STAYS

    def tick(self, now):
        if self.row is None or self.session.filled != self.session.space_id:
            return
        for eid in [eid for eid, (_, until) in self.boxes.items() if now > until]:
            del self.boxes[eid]
            self.session.remove_entity(eid)
        if self.state == NOT_ACTIVE and time.time() >= self.opens:
            self.become(PRE_ACTIVE)
        far = math.dist(self.session.position, self.row["pos"])
        nearest = min(way(self.row), key=lambda place: math.dist(self.session.position, place))  # during the event he goes where the enemies are
        self.see(nearest, NEAR + frontlines.AWAY)
        if self.state != ACTIVE:
            self.join(PRE_JOIN if self.state == PRE_ACTIVE and far < NEAR else NONE)
            return
        if math.dist(self.session.position, nearest) < RANGE:
            self.away = now
        self.join(JOINED if now - self.away < LEAVE else NONE)
        if self.front.cores:
            self.front.cores.tick(self)
        if self.front.platforms:
            self.front.platforms.tick(self)
        if self.front.detonators:
            self.front.detonators.tick(self, now)
        if self.front.shooting:
            self.front.shooting.tick(self)
        if self.front.course:
            self.front.course.look(self, now)
        if time.time() > self.ends or not self.fighters():  # nobody is here any more: it is lost
            self.over(False)
        elif self.leads() and self.front.course:
            if self.front.course.tick(self, now):
                self.over(True)
        elif self.leads():
            self.fight()


class Handlers:
    """The client's calls about the public events, for GateSession. The server sees by itself how near the player is."""
    def cs_Task__SetSpecialTopTask(self, eid, kind, on, *rest):
        """He follows the event, or his quest again."""
        if kind == PUBLIC and (self.publicevents.core_goal or not on):
            self.publicevents.follow(bool(on))

    def cs_PublicEvent__JoinPE(self, eid, event="", *rest):
        pass

    def cs_PublicEvent__PreJoinPE(self, eid, event="", *rest):
        pass

    def cs_PublicEvent__PreQuitPE(self, eid, *rest):
        pass

    def cs_PublicEvent__QuitPE(self, eid, *rest):
        pass
