"""The enemies of a place (issue #42): they stand at their places, patrol, and turn to the player when they
see him. They do not fight yet.

Their places are in the level scripts of the place (SpaceData, serverSpaceEvents), which tools/livetable.py
saves from the running game to runtime/levels. A single enemy (Monster) has its prefab there. A group
(BatchSpawn) only has a place: who belongs to it was known to the live server alone, so SOLDIERS is a guess.

The server decides what an enemy does and tells the client:
- it walks: State.HandleFromRPC(MOVE_NORMAL, the path), its position ten times a second, then IDLE;
- it looks at the player: the properties targetID and faceType. The upper body follows by itself, at most
  90 degrees; the legs follow yawAngle.
The client tells the server what an enemy can see (Perception.UpdateCandidateDataPacked)."""
import json
import math
import os
import random
import re
import struct
import time

import gate

LEVELS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "runtime", "levels")
IDLE, MOVE_NORMAL = 5, 180  # StateCmdType
FACE_DIRECTION, FACE_ENTITY = 0, 1  # UConst.FaceTypeEnum
IN_SIGHT, IN_FOCUS = 4, 2  # PackedCandidateData (1: the player is invisible)
CAMPS = {"Fallen": 3, "Cabal": 4, "Hive": 5, "Vex": 6}  # UConst.CampRelation (2: the player)

RACES = {1002: "Fallen", 1003: "Cabal"}  # the first four digits of a place: Jiangshi, the Red Sea
SOLDIERS = {"Fallen": ["Dreg_Pistol", "Dreg_Pistol", "Vandal_Rifle", "Wretch_Spear"],
            "Cabal": ["Legionary_SlugRifle", "Legionary_SlugRifle", "Phalanx_SlugRifle", "Psion_SniperRifle"]}
SNIPERS = {"Fallen": "Vandal_WireRifle", "Cabal": "Psion_SniperRifle"}

NEAR, FAR = 100.0, 130.0  # metres from the player where a group appears and disappears
WALK, TURN = 1.5, math.radians(20)  # metres a second; the most that the legs turn in one step
STEP = 0.1  # seconds between two positions (UConst.NONPLAYER_SYN_INTERVAL)
FORGET = 6.0  # seconds without seeing the player until a group goes on


class Enemy:
    def __init__(self, eid, pos, yaw, perception):
        self.eid, self.pos, self.yaw, self.perception = eid, pos, yaw, perception
        self.to = None  # where it is walking to
        self.wait = math.inf  # when it goes on; it cannot walk before the client has asked for its states
        self.sees, self.turning = 0, False

    def notices(self, player):
        """Seconds until it is sure to have seen the player, as in NonPlayerPerceptionComponent.UpdateCandidateData."""
        kind, area = ("Sensitive", "visualSensitiveAreaRadius") if self.sees & IN_FOCUS else ("", "visualAreaRadius")
        far = min(math.dist(self.pos, player) / self.perception.get(area, 30.0), 1.0)
        times = [self.perception.get(name + kind, [0.5, 1.0]) for name in ("noticeTime", "recognitionTime")]
        return sum((b - a + 1) ** far - 1 + a for a, b in times)


class Group:
    """Enemies that belong together: their prefabs, the points where they stand, and between which they patrol."""
    def __init__(self, prefabs, point, yaw):
        self.prefabs, self.points, self.yaw, self.patrol = prefabs, [point], yaw, False
        self.members, self.alert, self.changed = [], False, 0.0  # changed: when it last saw what alert says


def level_groups(spaceno):
    """The groups of a place, from its level scripts."""
    race, groups = RACES.get(spaceno // 100), []
    for script in gate.game_table("SpaceData").get(str(spaceno), {}).get("serverSpaceEvents", []) if race else []:
        path = os.path.join(LEVELS, script + ".json")
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as f:
            entities = json.load(f)["Entities"]

        def yaw(entity):  # directions are relative to the parent
            turn = 0.0
            while entity:
                turn, entity = turn + entity["Edit"]["localDirection"][1], entities.get(entity["Edit"].get("parent"))
            return math.radians(turn)

        bosses, patrols, others, first = [], [], [], {}
        for e in entities.values():
            name, pos = e["Edit"].get("editName", ""), e.get("Property", {}).get("position")
            if e["Type"] == "Monster":
                bosses.append(Group([e.get("PrefabID")], pos, yaw(e)))
            elif e["Type"] == "BatchSpawn":
                kinds = [SNIPERS[race]] if "狙击" in name else random.Random(name).choices(SOLDIERS[race], k=3)
                group = Group([f"Common_{race}_{kind}_Normal" for kind in kinds], pos, yaw(e))
                if "巡逻" in name:  # patrol
                    patrols.append(group)
                    continue
                # a fight can have several waves (their names end with wave-number); here only the first one
                wave = re.search(r"(\d+)-\d", name)
                area, wave = (name[:wave.start()], int(wave[1])) if wave else (name, 0)
                first[area] = min(wave, first.get(area, wave))
                others.append((area, wave, group))
        for group in bosses + patrols:  # a patrol walks between the points of its boss and soldiers
            group.patrol = True
            group.points += [g.points[0] for g in bosses + patrols if 0 < math.dist(g.points[0], group.points[0]) < 50]
        groups += bosses + patrols + [group for area, wave, group in others if wave == first[area]]
    return groups


class Enemies:
    """The enemies that a session's player can meet."""
    def __init__(self, session):
        self.session, self.groups, self.prefabs = session, [], {}
        self.since, self.scripts = 0.0, []  # DRGATE_LEVELS

    def leave(self):
        """The player travels. The client drops the enemies by itself."""
        self.groups = []

    def arrive(self):
        self.since = time.monotonic()
        self.prefabs = self.prefabs or gate.game_table("BasePrefab/MonsterPrefab")
        self.groups = level_groups(self.session.spaceno) if self.prefabs else []
        if os.environ.get("DRGATE_LEVELS") == "1":
            self.scripts = sorted({script for spaceno, place in gate.game_table("SpaceData").items()
                                   if int(spaceno) // 100 in RACES for script in place.get("serverSpaceEvents", [])})

    def load_level(self):
        """DRGATE_LEVELS=1: the client loads the level scripts of all places one by one, so that
        tools/livetable.py --levels can save them. It loads one for an entity that names it: here for a
        character far below the player."""
        looks = next(iter(gate.game_table("BasePrefab/NpcPrefab").values()), {}).get("Property", {})
        x, y, z = self.session.position
        self.session.create_in_space("Npc", dict(looks, belongEtsName=self.scripts.pop(), entityKey="none"), (x, y - 60, z))

    def find(self, eid):
        """The enemy with this entity id, or None."""
        return next((e for group in self.groups for e in group.members if e.eid == eid), None)

    def create(self, group):
        n = len(group.prefabs)
        for i, prefab_id in enumerate(group.prefabs):
            prefab = self.prefabs.get(prefab_id)
            if prefab is None:
                continue
            x, y, z = group.points[0]
            if n > 1:  # around the point
                x, z = x + 2 * math.sin(math.tau * i / n), z + 2 * math.cos(math.tau * i / n)
            eid = self.session.create_in_space("Monster", dict(
                prefab["Property"], prefabID=prefab_id, rotation=[0.0, math.degrees(group.yaw), 0.0], level=1,
                hp=100.0, maxhp=100.0, camp=CAMPS.get(prefab["Property"].get("race"), 3),
                # without its weapons the client raises KeyErrors
                Weapon_weapons={weapon: {"isShow": True} for weapon in prefab.get("weaponIDList", [])}), (x, y, z))
            group.members.append(Enemy(eid, [x, y, z], group.yaw, prefab.get("Perception", {})))

    def remove(self, group):
        for e in group.members:
            self.session.remove_entity(e.eid)
        group.members, group.alert = [], False

    def ready(self, enemy):
        """The client asks for the states of an enemy that it has created. It is invisible until then."""
        self.session.entity_call("State.SyncStateData", self.session.avatar_id.decode(), {
            "activeStateKeys": ["Alive", "LowerIdle"], "activeStateParams": {},
            "suspendStateKeys": [], "suspendStateParams": {}}, eid=enemy.eid)
        enemy.wait = time.monotonic() + random.uniform(2, 8)

    def walk(self, enemy, to):
        enemy.to = to
        enemy.yaw = math.atan2(to[0] - enemy.pos[0], to[2] - enemy.pos[2])
        self.session.set_props(enemy.eid, {"focusDir": enemy.yaw})  # the upper body looks ahead
        self.session.entity_call("State.HandleFromRPC", MOVE_NORMAL, {"exArgs": {"path": [to]}, "moveMode": "Patrol"}, eid=enemy.eid)

    def stop(self, enemy):
        enemy.to, enemy.wait = None, time.monotonic() + random.uniform(4, 12)
        self.session.entity_call("State.HandleFromRPC", IDLE, {}, eid=enemy.eid)

    def notice(self, group, alert):
        """The group sees the player, or has lost sight of the player."""
        group.alert = alert
        for e in group.members:
            if alert and e.to:
                self.stop(e)
            self.session.set_props(e.eid, {"targetID": self.session.avatar_id.decode(), "faceType": FACE_ENTITY} if alert else
                                   {"targetID": "", "faceType": FACE_DIRECTION, "focusDir": e.yaw})

    def tick(self):
        """Ten times a second."""
        player, now, moved = self.session.position, time.monotonic(), []
        if player is None:
            return
        if self.scripts and now - self.since > 10:  # before, a change of joinEtsData throws them out again
            self.load_level()
        for group in self.groups:
            away = math.dist(player, group.points[0])
            if not group.members and away < NEAR:
                self.create(group)
            elif group.members and away > FAR:
                self.remove(group)
            seen = [e.notices(player) for e in group.members if e.sees & IN_SIGHT]
            if bool(seen) == group.alert:
                group.changed = now
            elif now - group.changed > min(seen, default=FORGET):
                self.notice(group, bool(seen))
            for e in group.members:
                if e.to:
                    moved.append(self.advance(e))
                elif group.alert:
                    self.turn(e, player)
                elif group.patrol and now > e.wait:
                    x, y, z = random.choice(group.points)
                    self.walk(e, [x + random.uniform(-2, 2), y, z + random.uniform(-2, 2)])
        if moved:
            self.session.call("update_aoi_info", b"".join(gate.pb_field(1, info) for info in moved), quiet=True)

    def advance(self, enemy):
        """One step on its way; returns the PositionInfo."""
        way = math.dist(enemy.pos, enemy.to)
        if way > WALK * STEP:
            enemy.pos = [a + (b - a) * WALK * STEP / way for a, b in zip(enemy.pos, enemy.to)]
        else:
            enemy.pos = enemy.to
            self.stop(enemy)
        return position_info(self.session.guids[enemy.eid], enemy.pos, enemy.yaw, WALK)

    def turn(self, enemy, player):
        """The legs follow when the player is too far to the side for the upper body."""
        to = math.atan2(player[0] - enemy.pos[0], player[2] - enemy.pos[2])
        side = (to - enemy.yaw + math.pi) % math.tau - math.pi
        enemy.turning = abs(side) > (TURN if enemy.turning else math.pi / 3)
        if enemy.turning:
            enemy.yaw += math.copysign(TURN, side)
            self.session.set_props(enemy.eid, {"yawAngle": enemy.yaw})


def position_info(guid, pos, yaw, speed):
    """PositionInfo {guid, pos, dir, speed, stamp}. The stamp is a clock in ms, of which only 15 bits count."""
    floats = lambda *v: b"".join(struct.pack("<Bf", i << 3 | 5, x) for i, x in enumerate(v, 1))
    return (gate.pb_field(1, guid) + gate.pb_field(4, floats(*pos)) + gate.pb_field(5, floats(yaw)) +
            struct.pack("<Bf", 6 << 3 | 5, speed) + gate.pb_field(7, int(time.time() * 1000) % 0x8000))
