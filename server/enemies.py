"""The enemies of a place (issues #42, #56): they stand at their places and patrol. When they see the player they turn to
him, shoot or strike (combat.py), look for a better place and come closer.

Their places are in the level scripts of the place (SpaceData, serverSpaceEvents), which tools/livetable.py
saves from the running game to runtime/levels. A single enemy (Monster) has its prefab there. A group
(BatchSpawn) only has a place: who belongs to it was known to the live server alone, so SOLDIERS is a guess.

The server decides what an enemy does and tells the client:
- it walks: State.HandleFromRPC(MOVE_NORMAL, the path), its position ten times a second, then IDLE. In a fight
  Behavior_posture says how: MoveF is a walk, in any direction and with the eyes on the player; RunF is a run;
- it looks at the player: the properties targetID and faceType. The upper body follows by itself, at most
  90 degrees; the legs follow yawAngle.
The client tells the server what an enemy can see (Perception.UpdateCandidateDataPacked)."""
import asyncio
import base64
import collections
import functools
import json
import math
import os
import random
import re
import struct
import time

import bootcamp
import bulwark
import camps
import combat
import exploration
import frontlines
import gate
import ground
import haven
import legacy
import leviathan
import missions
import nine
import prey
import publicevents
import races
import training
import trove
import walker

LEVELS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "runtime", "levels")
IDLE, ALIVE, BORN_DONE, ENTER_SPACE, MOVE_NORMAL = 5, 49, 52, 146, 180  # StateCmdType
FADES_IN, FADING, SEEN = 6, 1.5, 80.0  # BORN_GRADIENT; seconds (measured: the outline shows for about that long); metres, ours
BORN_TYPE, BORN_TO, BORN_EDGE, BORN_FROM, BORN_END = 17, 18, 19, 20, 21  # UConst.BornInfo: how an enemy arrives
FACE_DIRECTION, FACE_ENTITY, FACE_WAY = 0, 1, 5  # UConst.FaceTypeEnum
WALK, RUN = "MoveF", "RunF"  # UConst.PostureType
IN_SIGHT, IN_FOCUS = 4, 2  # PackedCandidateData (1: the player is invisible)
CAMPS = {"Fallen": 3, "Cabal": 4, "Hive": 5, "Vex": 6}  # UConst.CampRelation (2: the player)

RACES = {1002: "Fallen", 1003: "Cabal"}  # the first four digits of a place: Jiangshi, the Red Sea
SOLDIERS = {"Fallen": ["Dreg_Pistol", "Dreg_Pistol", "Vandal_Rifle", "Wretch_Spear"],
            "Cabal": ["Legionary_SlugRifle", "Legionary_SlugRifle", "Phalanx_SlugRifle"]}
SNIPERS = {"Fallen": "Vandal_WireRifle", "Cabal": "Psion_SniperRifle"}
ARMED = [*{f"Common_{race}_{kind}_Normal" for race in SOLDIERS for kind in [*SOLDIERS[race], SNIPERS[race]]},
         "Destination_Cabal_Centurion_BFG_MiniBoss_RS", "Destination_JSC_Fallen_Captain_Rifle_Boss",
         "Common_Fallen_Shank_Pistol_Normal", "M1_Fallen_Walker_Multi_Parent_Base", "Common_NPC_Guerrilla_RedSea"]  # DRGATE_LEVELS: all that shoot or strike

APART = 20.0  # metres between two places of a fight, ours
NEAR, FAR = 100.0, 130.0  # metres from the player where a group appears and disappears
TURN = math.radians(20)  # the most that the legs turn in one step
STEP = 0.1  # seconds between two positions (UConst.NONPLAYER_SYN_INTERVAL)
LANDS = 0.5  # seconds before an enemy has arrived from which on we say that it is there
FORGET = 6.0  # seconds without seeing the player until a group goes on
CLOAKED, CLOAKS = re.compile("Fallen_Marauder_Blade"), 1.0  # who is see-through, and how many seconds after the client has him
CLOAK = tuple("CommonCombatant.combatant_state_fallen_marauder_blade_stealth" + part for part in ("attack", "state"))  # WorkFlowData
RETURN = 60.0  # seconds until a group that was killed is back, however near the player is; as a player of the live game remembers it (docs/port.md)
UNSEEN = 60.0  # metres; ours

# What an enemy does in a fight was known to the live server alone ("AI" in MonsterPrefab only has a name for it). So this
# is ours, after a recording of a strike: a soldier walks two to six metres, now and then, and comes closer until he is
# 10 to 25 metres away, a sniper only steps aside, and who fights with a blade runs to the player.
STEPS, REST, HASTE = (2.0, 6.0), (1.5, 5.0), (0.3, 1.0)  # metres, and seconds until the next ones, of a soldier and of a blade
SOLDIER, SNIPER = (10.0, 25.0), (15.0, 60.0)  # metres from the player, at least and at most
CLOSE = 2.0  # metres: nobody walks closer to the player
CALL = 25.0  # metres: so far away the others of a fight hear who has seen the player (ours)
LEASH = 40.0  # metres: so far an enemy goes from its post
LOST = 1.5  # seconds without seeing the player until it goes to where he was
NEARER = 1.6  # another player has to be so much nearer before an enemy turns to him. Ours
LAG = 0.5  # seconds: so old can be what the client says about what an enemy sees
SHIP = 13.0  # metres a second: a Tomb Ship (BaseModel)
SHIP_LOADS = 1.0  # seconds until the client has it; ours, as in chase.py
STEADY = 3  # CurveMotionMode.UNIFORM_MOTION
CROWD = 6  # DRGATE_LEVELS: so many show their blows at the same time
CONVERSATIONS = "DialogData"  # and this is not a level script


@functools.lru_cache(maxsize=None)
def speeds(prefab_id):
    """Metres a second at which an enemy walks and runs, as fast as its legs move (BaseModel). The live server did the same."""
    look = combat.table("BasePrefab/MonsterPrefab").get(prefab_id, {}).get("Property", {})
    model = combat.table("BaseModel").get(str(look.get("charid")), {}).get("TempProperty", {})
    return {posture: model.get(name, usual) * look.get("scale", 1.0)
            for posture, name, usual in ((WALK, "walkspeed", 1.5), (RUN, "runspeed", 6.5))}


def direction(a, b):
    return math.atan2(b[0] - a[0], b[2] - a[2])


class Enemy:
    def __init__(self, eid, prefab_id, pos, yaw, fight):
        self.eid, self.prefab_id, self.pos, self.yaw = eid, prefab_id, pos, yaw
        self.perception = combat.table("BasePrefab/MonsterPrefab").get(prefab_id, {}).get("Perception", {})
        self.sight = self.perception.get("visualAreaRadius", 30.0)  # metres: it does not see any farther
        self.flies = any(kind in prefab_id for kind in combat.FLYERS)
        self.stands = bool(combat.STAND.search(prefab_id))
        self.gun = combat.gun(prefab_id, fight.scene, fight.level)
        self.blows = combat.blows(prefab_id, fight.scene, fight.level)
        self.shot = self.shots = 0  # of a burst
        self.warns, self.warnings = False, 0  # it misses on purpose, and how often it will
        self.shoots = 0.0  # when it shoots or strikes again
        self.again, self.rests = {}, 0.0  # the skills of combat.SECRET come later than that: when each of them, and when the next one
        self.strike = []  # what is still to come of a blow: when, and the call
        self.blade = any(blow.reach <= combat.LEAP for blow in self.blows.values()) or (
            self.gun is None and any(self.blows[name].known for name in combat.secret(prefab_id)[1]))
        passive = combat.table("BasePrefab/MonsterPrefab").get(prefab_id, {}).get("Skill", {}).get("passiveSkills") or []
        self.bursts = next((name for name in passive if name in combat.BURSTS), None)  # the skill with which it blows itself up
        self.walker = None  # the legs and the core of the one that has them (walker.py)
        self.dazed = 0.0  # until then it does nothing (shields.py)
        self.least = 0.0  # no hit takes more than what is above that (servitor.py)
        self.immune, self.led = False, False  # nothing hurts it; it only does what the boss's part says (strikes.py)
        self.marches = False  # it goes on, whoever it sees (bulwark.py)
        self.hosted = False  # the player's client moves it (chase.py)
        self.home, self.away = list(pos), False  # its post, and whether a fight has led it away from there
        self.way, self.speed = [], 0.0  # the points that it is still walking to
        self.seeks = False  # it goes to where the player was
        self.post = None  # where it is walking to from a door
        self.waits, self.asked = False, math.inf  # hidden until its time comes, and when the client asked for its states
        self.arrival, self.arrives = None, math.inf  # how it comes (BornInfo) and how many seconds that takes; when it is there
        self.wait = math.inf  # when it goes on; it cannot walk before the client has asked for its states
        self.fresh = True  # it has not chosen anybody yet
        self.whom, self.eyes = None, {}  # whom it goes for: a guest of the mission (crew.py), or None for its host; what it sees of each of them
        self.bait, self.picks = None, 0.0  # the bot next to that player whom it goes for instead (bots.py), and when it chooses again
        self.turning = False
        self.group, self.level, self.by = None, fight.level, set()  # of the place, the same for several players (camps.py); who has hurt it
        self.seen = self.lost = 0.0  # since when it sees the player, or does not see him any more
        self.sure = 0.0  # from when on that is right again, after the player was somewhere else at once
        self.parts = []  # its turrets: they stand where it stands, and shoot by themselves

    @property
    def sees(self):
        """What the client of the player that it goes for has said (PackedCandidateData)."""
        return self.eyes.get(self.whom, 0)

    @sees.setter
    def sees(self, flags):
        self.eyes[self.whom] = flags

    @property
    def in_sight(self):
        """Whether it sees the player."""
        return bool(self.sees & IN_SIGHT) and time.monotonic() > self.sure and not self.marches

    def sees_him(self, one, host):
        """The same for any of those who are in the mission."""
        whom = None if one is host else one
        return self.in_sight if whom is self.whom else bool(self.eyes.get(whom, 0) & IN_SIGHT)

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
        self.pack, self.called = (), 0.0  # the other groups of its fight; when one of those near it has seen the player last
        self.once = False  # it does not come back (the enemies of a mission)
        self.name, self.props = None, {}  # in the level script of a strike; more properties of its enemies
        self.spot = None  # where the player was when one of them saw him last
        self.key, self.owner, self.guests = None, None, []  # its number, if it belongs to the place; who thinks for it, who else has it (camps.py)
        self.back, self.rest = 0.0, RETURN  # when it can come back after the player has killed it, and so many seconds later

    def empty(self):
        """The same group for somebody who does not have it now."""
        new = Group(self.prefabs, self.points[0], self.yaw)
        new.points, new.patrol, new.back, new.rest, new.key = list(self.points), self.patrol, self.back, self.rest, self.key
        return new


def level_groups(spaceno):
    """The groups of a place, from its level scripts."""
    race, groups = RACES.get(spaceno // 100), []
    for script in combat.table("SpaceData").get(str(spaceno), {}).get("serverSpaceEvents", []) if race else []:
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

        bosses, patrols, others, kept, first = [], [], [], [], {}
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
                # a fight can have several waves (their names end with wave-number); here only the first one, and what stands somewhere else:
                # in the Red Sea these numbers are places, up to 110 m from each other
                wave = re.search(r"(\d+)-\d", name)
                area, wave = (name[:wave.start()], int(wave[1])) if wave else (name, 0)
                first[area] = min(wave, first.get(area, wave))
                others.append((area, wave, group))
        for group in bosses + patrols:  # a patrol walks between the points of its boss and soldiers
            group.patrol = True
            group.points += [g.points[0] for g in bosses + patrols if 0 < math.dist(g.points[0], group.points[0]) < 50]
        groups += bosses + patrols
        for area, wave, group in sorted(others, key=lambda one: one[:2]):
            here = [other for name, other in kept if name == area]
            if wave == first[area] or min(math.dist(group.points[0], other.points[0]) for other in here) > APART:
                kept.append((area, group))
        groups += [group for _, group in kept]
    return groups


class Enemies:
    """The enemies that a session's player can meet."""
    def __init__(self, session):
        self.session, self.groups = session, []
        self.flights = {}  # ships that only fly by: entity id -> (their way, until they have it; when they set off, when they are gone)
        self.ground, self.trail = ground.Ground(), collections.deque(maxlen=int(LAG / STEP))  # where the player was a moment ago
        self.safe = None  # where no enemy saw the player the last time
        self.asked = set()  # DRGATE_LEVELS: what the client was asked for; empty when it has everything
        self.since, self.scripts, self.shown = 0.0, [], {}  # DRGATE_LEVELS: what is still to load; who shows his blows, until when

    def leave(self):
        """The player travels. The client drops the enemies by itself."""
        self.groups, self.shown, self.ground, self.flights = [], {}, ground.Ground(), {}
        self.trail.clear()
        self.session.shields.elites.clear()

    def arrive(self):
        self.since, self.safe = time.monotonic(), self.session.position
        self.session.camps.arrive()
        own = level_groups(self.session.spaceno) if combat.table("BasePrefab/MonsterPrefab") else []
        for number, group in enumerate(own if not self.session.dungeon else ()):
            group.key, group.owner = number, self.session
        self.groups += own
        if os.environ.get("DRGATE_LEVELS") == "1":
            armed, scripts = self.session.strikes.needs()
            quests = [*map(int, combat.table("TaskData"))]
            self.scripts = [*dict.fromkeys([*ARMED, *armed, *combat.secrets(), *combat.bosses(), *missions.kinds(), *self.session.quests.bosses()]), *dict.fromkeys([
                *scripts, *haven.THINGS, "Haven_Fishing", *races.scripts(), *sorted(
                {script for spaceno, place in combat.table("SpaceData").items()
                 if int(spaceno) // 100 in RACES for script in place.get("serverSpaceEvents", [])}),
                # those of the quests that say which enemy stands at a certain spot
                *(script for script, things in combat.table("Ets2Data/PyNeedEtsData").items()
                  if any(thing["entityType"] == "Monster" for thing in things.values())), *missions.scripts(), *nine.scripts(), *prey.scripts(),
                *legacy.scripts(), *bulwark.scripts(), *leviathan.scripts(), *trove.scripts(), *exploration.scripts(),
                *training.scripts(), *bootcamp.scripts(), *frontlines.scripts(prepare=True), *publicevents.scripts(), *self.session.quests.needs()]),
                *(quests[at:at + 10] for at in range(0, len(quests), 10)), CONVERSATIONS]
            self.asked = {name for name in self.scripts if isinstance(name, str)}

    def load_level(self, now):
        """DRGATE_LEVELS=1: the client loads the names of the conversations, the scripts of all quests, the level scripts and the skills
        of the enemies one after the other, so that tools/gamedata.py can save them. It looks up the conversations when it hears what one
        can do with a character, and loads a level script for an entity that names it, and a skill for an enemy that uses it: here far
        below the player, and only a few at a time. When there are many, the client leaves some out."""
        for enemy in [enemy for enemy, until in self.shown.items() if now > until]:
            self.session.remove_entity(enemy.eid)
            del self.shown[enemy]
        if not self.scripts:  # tools/prepare.py has saved the scripts of the quests meanwhile, and they name more of them
            self.scripts = [name for name in self.session.quests.needs(again=True) if name not in self.asked]
            self.asked.update(self.scripts)
        if not self.scripts and not self.shown:
            self.session.log("DRGATE_LEVELS: the client has loaded everything. Now run tools/gamedata.py")
            self.asked = set()
        if not self.scripts or len(self.shown) >= CROWD:
            return
        name, (x, y, z) = self.scripts.pop(), self.session.position
        if name == CONVERSATIONS:
            for eid in [*self.session.quests.standing][:1]:
                self.session.entity_call("InteractAvatar.OnReciveInteractChoiceList", eid.decode(), [], 0, eid=self.session.avatar_id)
        elif isinstance(name, list):
            for quest in name:
                self.session.quests.load(quest)
            if not self.scripts or not isinstance(self.scripts[-1], list):
                self.session.log("DRGATE_LEVELS: the client has the scripts of the quests")
        elif name in combat.table("BasePrefab/MonsterPrefab"):
            enemy, fight = self.enemy(name, (x, y - 60, z), 0.0), self.session.combat
            enemy.blows.update(combat.skills(name, fight.scene, fight.level, combat.named(name)[1]))
            self.shown[enemy] = now + 20
        else:
            looks = next(iter(combat.table("BasePrefab/NpcPrefab").values()), {}).get("Property", {})
            self.session.create_in_space("Npc", dict(looks, belongEtsName=name, entityKey="none"), (x, y - 60, z))

    def find(self, eid):
        """The enemy with this entity id, or None. The turrets of a tank are here, too."""
        return next((e for group in self.near() for one in group.members for e in (one, *one.parts) if e.eid == eid), None)

    def near(self):
        """All groups that the player has, also those that another one thinks for (camps.py)."""
        return [*self.groups, *self.session.camps.visits.values()] if self.session.camps.visits else self.groups

    def here(self, group):
        """The others who are there and have this group."""
        now = time.monotonic()
        return [*self.session.crew.here(), *(one for one in (group.guests if group else ())
                                             if one.arrived and one.position and now - one.last_seen < camps.SILENT)]

    def standing(self, group):
        """Whom it can attack: the player, and the others."""
        return [one for one in (self.session, *self.here(group)) if not one.combat.dead]

    def guests(self, enemy):
        return camps.of(enemy).guests if camps.of(enemy) else ()

    def report(self):
        """The client says what the shots of these hit."""
        self.session.combat.watch([e for group in self.near() if group.alert for one in group.members for e in (one, *one.parts)])

    def appears(self, prefab_id, position):
        """How an enemy comes that has no door and no edge, if the player can see it: its outline shows, and then the rest (BORN_GRADIENT). Without
        that it is there from one picture to the next. Bosses have an entrance of their own."""
        at = self.session.position
        if at is None or math.dist(at, position) > SEEN or walker.built_like(prefab_id) or missions.is_boss([prefab_id]):
            return None
        return {BORN_TYPE: FADES_IN, BORN_FROM: list(position)}, FADING

    def add(self, prefab_id, position, yaw=0.0, *hp, door=None, arrival=None, **props):
        """An enemy of a mission. It comes only once, and from its door if it has one, or as `arrival` says (BornInfo, seconds). The client
        lets it walk and jump from where it is created, not from BORN_FROM. props: more of its properties."""
        group = Group([prefab_id], position, math.radians(yaw))
        group.once = True
        group.members.append(self.enemy(prefab_id, arrival[0][BORN_FROM] if arrival else door or position, group.yaw, *hp, **props))
        group.members[0].post = list(position) if door and not arrival else None
        group.members[0].arrival = arrival
        self.groups.append(group)
        return group.members[0].eid

    def together(self, eids, spots=()):
        """The enemies of a fight of a mission: who sees the player calls the others near him, and they know the ground between them and
        between these spots. Without that, whoever does not see the player himself stands still, because there he has not walked yet."""
        pack = [group for group in self.groups if any(e.eid in eids for e in group.members)]
        for group in pack:
            group.pack = pack
        for a, b in ground.lanes([*(group.points[0] for group in pack), *spots]):
            self.ground.learn(a, b, 1)

    def call(self, group, player, now):
        for other in group.pack:
            if other is not group and math.dist(other.points[0], group.points[0]) < CALL:
                other.spot, other.called = player, now

    def come(self, name, prefabs, point, yaw, arrival, props):
        """A group of a strike. It comes only once. arrival: how it gets to its point (BornInfo), and in how many seconds."""
        group = Group(prefabs, list(point), yaw)
        group.name, group.once, group.props = name, True, props
        self.groups.append(group)
        self.create(group, arrival)
        return group

    def alive(self, names=None):
        """The enemies that are not dead, without the boss, or those that are in these groups of a strike."""
        return [e for group in self.near() for e in group.members
                if (not e.led if names is None else group.name in names) and self.session.monsters.get(e.eid, 0) > 0]

    def enemy(self, prefab_id, position, yaw, *hp, **props):
        eid = self.session.create_monster(prefab_id, position, math.degrees(yaw), *hp, **props)
        whole = Enemy(eid, prefab_id, list(position), yaw, self.session.combat)
        whole.parts = [Enemy(part, name, whole.pos, yaw, self.session.combat) for part, name in self.session.parts_of(eid).items()]
        if walker.built_like(prefab_id):
            whole.walker = walker.Walker(self.session, whole)
        return whole

    def create(self, group, arrival=None):
        n = len(group.prefabs)
        for i, prefab_id in enumerate(group.prefabs):
            prefab = combat.table("BasePrefab/MonsterPrefab").get(prefab_id)
            if prefab is None:
                continue
            x, y, z = group.points[0]
            if n > 1:  # around the point
                x, z = x + 2 * math.sin(math.tau * i / n), z + 2 * math.cos(math.tau * i / n)
            for turn in range(0, 360, 45):  # there is room around it
                self.ground.learn([x, y, z], [x + 3 * math.sin(math.radians(turn)), y, z + 3 * math.cos(math.radians(turn))], 1)
            if arrival and arrival[0][BORN_TYPE] == FADES_IN:
                arrival = {**arrival[0], BORN_FROM: [x, y, z]}, arrival[1]
            enemy = self.enemy(prefab_id, arrival[0][BORN_FROM] if arrival else [x, y, z], group.yaw,
                               combat.health(prefab_id, self.session.combat.scene, self.session.combat.level),
                               CAMPS.get(prefab["Property"].get("race"), 3), **group.props)
            enemy.arrival = arrival and ({**arrival[0], BORN_TO: [x, y, z]}, arrival[1])
            group.members.append(enemy)
            if group.key is not None:
                for one in (enemy, *enemy.parts):
                    one.group = group
        self.session.camps.grown(group)

    def catch_up(self, eid):
        """A client that gets an enemy only now hears where it is walking."""
        enemy = self.find(eid)
        if enemy and enemy.group and enemy.way and enemy.wait < math.inf:
            self.session.entity_call("State.HandleFromRPC", MOVE_NORMAL, {
                "exArgs": {"path": enemy.way}, "moveMode": "Chase" if enemy.group.alert else "Patrol"}, eid=eid)

    def remove(self, group):
        for e in group.members:
            self.session.remove_entity(e.eid)
        group.members, group.alert = [], False

    def states(self, eid):
        """What an enemy is doing when the client starts to show it: the active states, their data, and those that wait."""
        enemy = self.find(eid)
        if enemy is None or enemy.arrival is None:
            return ["LowerIdle", "Alive"], {}, []
        how, seconds = enemy.arrival
        starts = time.time() + self.loads(enemy)
        return ["Born"], {"Born": {**how, BORN_END: starts + seconds, "enterTimeStamp": starts}}, ["LowerIdle"]

    def loads(self, enemy):
        """How much later than now it may begin to arrive."""
        return walker.LOADS if enemy.arrival[0][BORN_TYPE] == walker.BY_SHIP else 0.0

    def waits(self, eid):
        """The client asks for the states of an enemy. Without an answer it stays hidden, with its models loaded."""
        enemy = self.find(eid)
        if enemy and enemy.waits:
            enemy.asked = min(enemy.asked, time.monotonic())
        return bool(enemy and enemy.waits)

    def heads(self, eid, nudge=0.0):
        """The skiff flies where the enemy that it brings looks at that moment. The client has to be told, and passes over a value that it has."""
        enemy = self.find(eid)
        if enemy and enemy.arrival and self.loads(enemy):
            self.session.entity_call("ServerDirctionModify", enemy.yaw + nudge, eid=eid)

    def ship_comes(self):
        """The client has created a thing of its own: the skiff that brings an enemy, if one waits for it."""
        for group in self.groups:
            for enemy in group.members:
                if enemy.arrival and self.loads(enemy) and enemy.arrives < math.inf:
                    enemy.arrives = min(enemy.arrives, time.monotonic() + enemy.arrival[1])

    def arrived(self, enemy):
        """An enemy stands where it was going to."""
        enemy.home = enemy.pos = self.session.places[enemy.eid] = list(enemy.arrival[0][BORN_TO])
        enemy.arrival = None
        for state in (BORN_DONE, ALIVE):
            self.session.entity_call("State.HandleFromRPC", state, {}, eid=enemy.eid)
        if enemy.walker:  # it has come for the player, and does not have to look for him first
            enemy.walker.show_bar(walker.BAR)
            self.look(enemy, enemy.sees | IN_SIGHT)
            for group in (g for g in self.groups if enemy in g.members and not g.alert):
                group.changed = time.monotonic()
                self.notice(group, True)
            enemy.shoots = time.monotonic() + walker.SETTLES

    def ready(self, eid):
        """The client has the states of an enemy: from now on it can walk."""
        if enemy := self.find(eid):
            enemy.wait = time.monotonic() + random.uniform(2, 8)
            if enemy.arrival:
                enemy.arrives = time.monotonic() + self.loads(enemy) + enemy.arrival[1]
                if enemy.walker:
                    enemy.walker.show_bar(walker.NO_BAR)
            if enemy.post:
                self.walk(enemy, [enemy.post], RUN)
            if CLOAKED.search(enemy.prefab_id):
                asyncio.get_running_loop().call_later(CLOAKS, self.cloak, enemy)
        for enemy in self.shown:
            if enemy.eid == eid:
                start = time.monotonic() + 2  # its model comes a little later
                self.shown[enemy] = start + 3 * len(enemy.blows)
                for i, skill in enumerate(enemy.blows):
                    self.session.combat.strike(enemy, skill, start + 3 * i)

    def cloak(self, enemy):
        """A Marauder is see-through: the client has two workflows for that, and the live server started both (docs/strikes.md)."""
        if enemy.eid in self.session.guids and self.session.monsters.get(enemy.eid, 0) > 0:
            for flow in CLOAK:
                self.session.entity_call("WorkFlow.StartEntityWorkFlow", enemy.prefab_id + flow, base64.b64encode(gate.object_id()).decode(),
                                         f"{enemy.prefab_id}_{flow}", eid=enemy.eid)

    def look(self, enemy, flags, whom=None):
        """The client says what an enemy sees. whom: that of a guest."""
        if enemy.waits:
            return
        if whom is not enemy.whom:
            enemy.eyes[whom] = flags
            return
        if (enemy.sees ^ flags) & IN_SIGHT:
            enemy.seen = enemy.lost = time.monotonic()
        enemy.sees = flags

    def choose(self, enemy, group):
        """Whom an enemy goes for, if there are several: somebody whom it sees, and the nearest of them. It stays with him until another one is
        much nearer. A new one takes any of those who are about as near, else all of them would go for the host. That is ours."""
        def far(whom):
            return math.dist(enemy.pos, (whom or self.session).position)

        there = [None if one is self.session else one for one in self.standing(group)]
        seen = [one for one in there if enemy.eyes.get(one, 0) & IN_SIGHT]
        best = min(seen or there, key=far, default=None)
        if enemy.fresh and there and len(self.here(group)) == len(self.session.crew.guests) + len(group.guests):  # not while somebody is still loading
            enemy.fresh, near = False, far(best)
            best = random.choice([one for one in seen or there if far(one) <= near * NEARER])
            if best is enemy.whom:
                return
        elif best is enemy.whom or enemy.whom in (seen or there) and far(best) * NEARER > far(enemy.whom):
            return
        enemy.seen = enemy.lost = time.monotonic()
        for one in (enemy, *enemy.parts):
            one.whom = best
            if group.alert:
                self.session.set_props(one.eid, {"targetID": self.target(one).avatar_id.decode()})

    def forget(self, guest):
        """A guest is not there any more: those who went for him choose somebody else."""
        for group in self.groups:
            for enemy in group.members:
                for one in (enemy, *enemy.parts):
                    one.eyes.pop(guest, None)
                if enemy.whom is guest:
                    self.choose(enemy, group)

    def target(self, enemy):
        """The session of the player that it goes for, or a bot."""
        return self.session.crew.bots.bait(enemy) or enemy.whom or self.session

    def fly(self, ship, start, end):
        """A ship that is flying (below) sets off as soon as the client has it."""
        since = time.monotonic() + SHIP_LOADS
        self.flights[ship] = [list(start), list(end)], since, since + math.dist(start, end) / SHIP

    def flying(self):
        """What a ship needs so that the client flies it (NonPlayerCurveMotionComponent): it puts a MonsterShip into its place in every
        picture. With our positions it stood still for up to 0.4 s and then jumped."""
        me = (self.session.crew.empty and self.session.crew.speaker() or self.session).avatar_id.decode()
        return {"Hosting_hostingAvtID": me, "Hosting_candidate": [me], "Hosting_hostingData": {
            "defaultSpeed": SHIP, "minSpeed": SHIP, "maxSpeed": SHIP, "isPause": 0, "pathID": "", "route": [], "storylineName": "",
            "isServerCtrlDir": 0, "enablePitch": 0, "mode": STEADY}}

    def flown(self, now):
        """The ships get their way, not before the client has them: then it only asks where they are. At its end each one leaves."""
        for ship, (way, since, until) in list(self.flights.items()):
            if now >= until or ship not in self.session.guids:
                del self.flights[ship]
                self.session.remove_entity(ship)
            elif way and now >= since:
                self.flights[ship] = None, since, until
                self.session.set_attr(ship, ["Hosting_hostingData", "route"], way)

    def walk(self, enemy, way, posture=None):
        """An enemy sets off along these points. posture: of a fight."""
        if enemy.hosted:
            return
        runs, speed = posture == RUN and enemy.way and enemy.speed, speeds(enemy.prefab_id)[posture or WALK]
        enemy.way, enemy.speed = list(way), speed
        enemy.yaw = direction(enemy.pos, way[0])
        if runs == speed:  # it already runs, only to another place
            self.session.entity_call("SetMoveNavPath", [enemy.pos, *way], eid=enemy.eid)
            return
        # the upper body looks ahead, or in a fight at the player, unless the enemy runs
        self.session.set_props(enemy.eid, {"focusDir": enemy.yaw} if posture is None else
                               {"Behavior_posture": posture, "faceType": FACE_WAY if posture == RUN else FACE_ENTITY})
        self.session.entity_call("State.HandleFromRPC", MOVE_NORMAL, {
            "exArgs": {"path": enemy.way}, "moveMode": "Chase" if posture else "Patrol"}, eid=enemy.eid)

    def stop(self, enemy, alert=False):
        if enemy.post:
            enemy.home = list(enemy.pos)
        rest = (4, 12) if not alert else REST if enemy.gun else HASTE
        enemy.way, enemy.post, enemy.seeks, enemy.wait = [], None, False, time.monotonic() + random.uniform(*rest)
        self.session.entity_call("State.HandleFromRPC", IDLE, {}, eid=enemy.eid)
        if alert:
            self.session.set_props(enemy.eid, {"faceType": FACE_ENTITY})

    def notice(self, group, alert):
        """The group sees the player, or has lost sight of the player."""
        group.alert = alert
        for e in group.members:
            if e.way and not e.post:
                self.stop(e)
            if alert and e.gun:
                e.warnings = random.randint(*e.gun.warnings)
            if alert and not e.away:
                e.home = e.pos
            for one in (e, *e.parts):
                self.session.set_props(one.eid, {"targetID": self.target(e).avatar_id.decode(), "faceType": FACE_ENTITY} if alert else
                                       {"targetID": "", "faceType": FACE_DIRECTION, "focusDir": e.yaw})
            if e.wait < math.inf:
                e.wait = time.monotonic() + random.uniform(*(HASTE if e.blade and not e.gun else REST))

    def tick(self):
        """Ten times a second."""
        player, now, moved = self.session.position, time.monotonic(), []
        if player is None:
            return
        if not self.session.arrived:
            self.lose(now)
        if self.asked and now - self.since > 10:  # before, a change of joinEtsData throws them out again
            self.load_level(now)
        for e in self.shown:
            self.session.combat.go_on(e, now)
        self.learn(player, now)
        self.flown(now)
        moved += self.session.zev.tick(player, STEP)
        moved += self.session.militia.tick(now)
        for work in list(self.session.quests.work.values()):
            moved += work.tick(player, STEP)
        hidden, changed, others = True, False, set()
        for group in self.groups[:]:
            mine = math.dist(player, group.points[0])
            if theirs := self.session.camps.visits.get(group.key):
                hidden = hidden and not theirs.alert and mine > UNSEEN / 2
                self.session.camps.stay(theirs, mine, FAR)
                continue
            away = min((mine, *(math.dist(one.position, group.points[0]) for one in self.here(group))))
            if group.guests and mine > FAR >= away:
                self.session.camps.hand_over(group)
                continue
            here = [e for e in group.members if e.eid in self.session.monsters]
            if group.members and not here:  # the player has killed them all
                if group.back <= now:  # else that counts since the last one fell (camps.py)
                    group.back = now + group.rest
                    self.session.camps.died(group)
                if group.once:
                    self.groups.remove(group)
                    camps.Camps.over(group)
            group.members = here
            if group.once:
                pass
            elif here and away > FAR:
                self.remove(group)
            elif not here and away < NEAR and (self.session.camps.visit(group) or now > self.session.camps.due(group)):
                if self.session.camps.visits.get(group.key):
                    continue
                self.create(group)
            alive = [e for e in group.members if self.session.monsters[e.eid] > 0]
            for e in alive if self.session.crew.guests or group.guests else ():
                self.choose(e, group)
            for e in alive:
                # The client forgets a player who is farther away than an enemy sees, and does not say so. The 10 metres are
                # for a player who comes: he must not be there for the client already, and not yet for us
                if e.sees and math.dist(e.pos, (e.whom or self.session).position) > e.sight + 10:
                    self.look(e, 0, e.whom)
            seen = [e for e in alive if e.in_sight and not self.target(e).combat.dead]
            seen, spot = [e.notices(self.target(e).position) for e in seen], self.target(seen[0]).position if seen else None
            hidden = hidden and not seen and away > UNSEEN / 2
            if seen:
                group.spot = spot
            if seen and group.alert:
                self.call(group, player, now)
            awake = bool(seen) or now - group.called < FORGET and bool(self.standing(group))
            if awake == group.alert:
                group.changed = now
            elif now - group.changed > min(seen, default=REST[0] if awake else FORGET):
                self.notice(group, awake)
                changed = True
                others.update(group.guests)
            for e in alive:
                if e.arrival and now > e.arrives - LANDS:  # the client takes this place as soon as it has arrived
                    moved.append(position_info(self.session.guids[e.eid], e.arrival[0][BORN_TO], e.yaw, 0.0))
                if e.arrival and now > e.arrives:
                    self.arrived(e)
                self.session.combat.go_on(e, now)
                for part in e.parts:
                    self.turret(part, e, group.alert and self.target(e).position, now)
                if e.way:
                    moved.append(self.advance(e, group.alert))
                if group.alert:
                    self.fight(e, group, self.target(e).position, now)
                elif e.way or now < e.wait:
                    pass
                elif e.away and math.dist(e.pos, e.home) < CLOSE:
                    e.away = False
                elif e.away:  # until it is there: else its post would be where it sees the player again on the way
                    self.walk(e, self.ground.way(e.pos, e.home) or [e.home])
                elif group.patrol:
                    x, y, z = random.choice(group.points)
                    self.walk(e, [[x + random.uniform(-2, 2), y, z + random.uniform(-2, 2)]])
        for group in self.session.camps.visits.values():
            if group.once:  # of a fight, which says who has it
                self.session.camps.look(group)
                hidden = hidden and not group.alert and math.dist(player, group.points[0]) > UNSEEN / 2
        if hidden and not self.session.combat.dead:
            self.safe = player
        if changed:
            for one in (self.session, *others):
                one.enemies.report()
        if moved:
            self.session.call("update_aoi_info", b"".join(gate.pb_field(1, info) for info in moved), quiet=True)

    def lose(self, now):
        """The player is on his way to another spot, or back from the dead: nobody follows him there. What the client has said
        about who sees him is old for a moment."""
        self.trail.clear()
        for group in self.groups:
            for e in group.members:
                if e.group and e.whom or e.eid not in self.session.monsters:  # that one stands where he was, or is gone
                    continue
                e.sure = now + 2 * LAG
                if group.alert and e.way and not e.post:
                    self.stop(e, True)

    def learn(self, player, now):
        """Where one can walk (ground.py)."""
        if self.trail and self.session.landed and math.dist(self.trail[-1], player) < 3:  # more is a teleport
            for known in (self.ground, *{one.owner.enemies.ground for one in self.session.camps.visits.values()}):
                known.learn(self.trail[-1], player)
        self.trail.append(player)
        then = self.trail[0]
        for e in (e for group in self.groups if group.alert for e in group.members):
            if e.in_sight and not (e.group and e.whom) and now - e.seen > 2 * LAG and random.random() < STEP / LAG and ground.level(e.pos, then):
                self.ground.learn(e.pos, then, 1)

    def fight(self, enemy, group, player, now):
        """What an enemy does when its group has seen the player."""
        sees, away = enemy.in_sight, math.dist(enemy.pos, player)
        if (enemy.strike or enemy.post or enemy.arrival or enemy.led or enemy.dazed or self.target(enemy).combat.dead or
                enemy.walker and enemy.walker.busy(now)):
            return
        skill = sees and self.session.combat.blow(enemy, away, now)
        if enemy.way and sees and (skill or away < CLOSE or enemy.seeks and enemy.gun):
            self.stop(enemy, True)
        if skill:
            enemy.yaw = direction(enemy.pos, player)
            self.session.combat.strike(enemy, skill, now)
            return
        if not enemy.way and not enemy.hosted:
            self.turn(enemy, player)
        if enemy.gun and sees and (not enemy.way or enemy.speed == speeds(enemy.prefab_id)[WALK]):
            self.session.combat.shoot(enemy, away, now)
        if now > enemy.wait and not enemy.stands and not enemy.hosted and (enemy.gun and not enemy.way or enemy.blade and not enemy.gun):
            enemy.wait = now + 0.7
            if way := self.charge(enemy, group, player, sees) if enemy.gun is None else self.better(enemy, group, player, sees, now):
                enemy.away, enemy.seeks = True, not sees
                self.walk(enemy, *way)

    def turret(self, part, whole, player, now):
        """The turret of a tank. The client says for each by itself whether it sees him. player: where he is, if they fight."""
        part.pos, away = whole.pos, player and math.dist(whole.pos, player)
        self.session.combat.go_on(part, now)
        if whole.walker and whole.walker.busy(now):
            return
        if not player or part.strike or whole.led or whole.immune or not part.in_sight or self.target(part).combat.dead:
            return
        if skill := self.session.combat.blow(part, away, now):
            self.session.combat.strike(part, skill, now)
        elif part.gun:
            self.session.combat.shoot(part, away, now)

    def towards(self, enemy, player):
        """The way to a player that an enemy sees: straight ahead. Down from a balcony, or up there, only one that we know."""
        return [player] if enemy.flies or ground.level(enemy.pos, player) else self.ground.way(enemy.pos, player)

    def charge(self, enemy, group, player, sees):
        """The way of an enemy that only strikes: to the player."""
        way = self.towards(enemy, player) if sees else self.ground.way(enemy.pos, group.spot)
        if way and math.dist(enemy.pos, way[-1]) > combat.REACH and (enemy.bursts or self.allowed(enemy, way[-1])):
            return shorter([enemy.pos, *way], -CLOSE), RUN

    def better(self, enemy, group, player, sees, now):
        """The way to a better place for an enemy with a gun, and whether it runs there."""
        away, (least, most) = math.dist(enemy.pos, player), SNIPER if enemy.gun.snipes else SOLDIER
        if not sees or away > most + STEPS[1]:
            way = self.towards(enemy, player) if sees else self.ground.way(enemy.pos, group.spot) if now - enemy.lost > LOST else None
            way = way and shorter([enemy.pos, *way], 2 * STEPS[1])
            while way and self.crowded(enemy, group, way[-1]):  # not all to the same place
                way = shorter([enemy.pos, *way], -2.5) if math.dist(enemy.pos, way[-1]) > 4 else None
            return (way, RUN) if way and self.allowed(enemy, way[-1]) else None
        places = []
        for _ in range(12):
            turn, length = random.uniform(-math.pi, math.pi), random.uniform(STEPS[0], STEPS[1] / 2 if enemy.gun.snipes else STEPS[1])
            x, z = enemy.pos[0] + length * math.sin(turn), enemy.pos[2] + length * math.cos(turn)
            to = [x, self.ground.heights.get((round(x), round(z)), enemy.pos[1]), z]
            if self.ground.knows(enemy.pos, to) and self.allowed(enemy, to) and not self.crowded(enemy, group, to):
                then = math.dist(to, player)
                places.append((max(least - then, then - most, 0.0) + random.random(), to))
        return ([min(places)[1]], WALK) if places else None

    def vanish(self, enemy):
        """An enemy dies because something is over. That is nobody's kill."""
        session = self.session
        session.monsters[enemy.eid] = 0.0
        session.set_props(enemy.eid, {"hp": 0.0})
        session.entity_call("State.Handle", combat.STATE_DIE, {"type": 0, "dir": 0, "zone": "", "elementType": 0}, eid=enemy.eid)
        asyncio.get_running_loop().call_later(6, session.remove_entity, enemy.eid)

    def hunt(self):
        """In some activities they do not stay where they were put, and those that do not see him look for him. Twice a second."""
        for enemy in self.alive():
            player = self.target(enemy).position or self.session.position
            enemy.home = list(player)
            if not enemy.way and not enemy.in_sight and not enemy.strike and not enemy.led and random.random() < 0.1:
                if way := self.ground.way(enemy.pos, player):
                    self.walk(enemy, way)

    def crowded(self, enemy, group, to):
        """Whether another one stands there, or is on its way there."""
        return any(math.dist(to, e.way[-1] if e.way else e.pos) < 2 for e in group.members if e is not enemy)

    def allowed(self, enemy, to):
        """An enemy does not go too far from its post."""
        return math.dist(to, enemy.home) < LEASH

    def moved(self, eid, pos):
        """An animation has moved an enemy, such as the leap of a blow: the client says where it is now."""
        if enemy := self.find(eid):
            if self.session.bulwark.data:
                self.session.bulwark.displaced(enemy, pos)
            enemy.pos = self.session.places[eid] = pos
            enemy.away = True
            self.ground.learn(pos, pos)

    def put(self, enemy, pos, *, advancing=False):
        """A skill has taken an enemy to another place."""
        if self.session.bulwark.data and not advancing:
            self.session.bulwark.displaced(enemy, pos)
        hard = self.session.prey.hardest
        displaced = hard and not advancing and math.dist(enemy.pos, pos) > 0
        enemy.home = enemy.pos = self.session.places[enemy.eid] = list(pos)
        info = position_info(self.session.guids[enemy.eid], enemy.pos, enemy.yaw, 0.0)
        self.session.call("update_aoi_info", gate.pb_field(1, info), quiet=True)
        if displaced:
            hard.displaced(enemy)

    def advance(self, enemy, alert):
        """One step on its way; returns the PositionInfo."""
        # Estimate Rampage speed from its damage bonus. Keep the base speed for posture checks and healing.
        speed = enemy.speed * (1.3 if self.session.prey.rampaging(enemy) else 1.0) * self.session.abilities.osiris.pace(enemy.eid)
        speed *= self.session.cordon.pace(enemy.eid)
        left = speed * STEP
        while enemy.way and left > 0:
            to = enemy.way[0]
            away, enemy.yaw = math.dist(enemy.pos, to), direction(enemy.pos, to)
            if away > left:
                enemy.pos = [a + (b - a) * left / away for a, b in zip(enemy.pos, to)]
            else:
                enemy.pos = list(enemy.way.pop(0))
            left -= away
        if not enemy.way:
            self.stop(enemy, alert)
        self.session.places[enemy.eid] = enemy.pos
        return position_info(self.session.guids[enemy.eid], enemy.pos, enemy.yaw, speed)

    def turn(self, enemy, player):
        """The legs follow when the player is too far to the side for the upper body."""
        to = math.atan2(player[0] - enemy.pos[0], player[2] - enemy.pos[2])
        side = (to - enemy.yaw + math.pi) % math.tau - math.pi
        enemy.turning = abs(side) > (TURN if enemy.turning else math.pi / 3)
        if enemy.turning:
            enemy.yaw += math.copysign(TURN, side)
            self.session.set_props(enemy.eid, {"yawAngle": enemy.yaw})


def shorter(way, length):
    """The first metres of a way, or without the last ones if length is negative. The first point is where the enemy stands."""
    if length < 0:
        length = max(sum(map(math.dist, way, way[1:])) + length, 0.1)
    points = []
    for a, b in zip(way, way[1:]):
        step = math.dist(a, b)
        if step >= length:
            return [*points, [p + (q - p) * length / step for p, q in zip(a, b)]]
        points.append(b)
        length -= step
    return points


def position_info(guid, pos, yaw, speed):
    """PositionInfo {guid, pos, dir, speed, stamp}. The stamp is a clock in ms, of which only 15 bits count."""
    floats = lambda *v: b"".join(struct.pack("<Bf", i << 3 | 5, x) for i, x in enumerate(v, 1))
    return (gate.pb_field(1, guid) + gate.pb_field(4, floats(*pos)) + gate.pb_field(5, floats(yaw)) +
            struct.pack("<Bf", 6 << 3 | 5, speed) + gate.pb_field(7, int(time.time() * 1000) % 0x8000))
