"""Fights: the enemies shoot and strike at the player, who loses health, recovers, dies and comes back (docs/port.md, "Fights").

The client does most of it: it plays the shot of an enemy, lets the bullet fly as inaccurately as the game wants it,
finds out whether it hits, and shows it. The server decides when an enemy shoots and what a hit costs:
- a shot is two calls to the enemy, one right after the other: State.HandleFromRPC(STATE_SHOOT, its skill) and
  Skill.RpcSkillTimelineAction, which plays the one frame of the skill that makes the bullet;
- cidList gives the bullet a number. The client reports its hit under that number, together with the player's own
  (SkillLite.HandleTotalSkillLiteEventFromRPC), if the enemy is in the player's SkillLite_assistReportList;
- a blow is State.HandleFromRPC(STATE_STRIKE, its skill), and Skill.RpcSkillTimelineAction when the enemy leaps to the
  player. The client reports whom it has hit (Skill.ReportSkillTimelineActionData);
- the burst of an exploding Shank is the server's alone: the client only shows it.
The numbers are those of the game's tables, or of its ConstData where a comment names it."""
import asyncio
import collections
import functools
import itertools
import math
import random
import time

import artifacts
import gate

STATE_DIE, STATE_REBORN, STATE_SHOOT, STATE_STRIKE, STATE_STRUCK, STATE_LAST_WORDS = 50, 53, 220, 222, 223, 396  # UConst.StateCmdType
KEY_ID, KEY_HIT_PART, KEY_HIT_POS = 1, 26, 27  # USkillLiteContextKey.LogicContextKeyCode

# How hard a place is (CombatSceneData), by the first four digits of its number: Jiangshi, the Red Sea. A mission has
# its own in DungeonData
SCENES = {1002: "目的地江石站", 1003: "目的地红海"}
HIGHEST = 100  # level. A scene with 998 has none of its own
HEALTH_AFTER, SHIELD_AFTER = 2.5, 4.0  # seconds without a hit until they recover (LEAVE_BATTLE_STATE_INTERVAL_HP, _SHIELD)
# What a hit takes from the shield and from the health of a player: DamageHPShieldData, rate 3 and 1, the same for
# everything that hits (CombatUtils.CalcDamageRateForHPShield)
SHIELD_RATE, HEALTH_RATE = 1.0, 0.5
DEFENCE_LEVEL, DEFENCE, SKILL = 15.0, 250.0, 125.0  # DEFENSE_LEVEL, DEFENSE_CONST, ABILITY_EFFECT_RATIO: see Combat.toughness, .skilled
FAR, NEAR = 30.0, 15.0  # metres: DEC_FAR_DAMAGE_RANGE, DEC_CLOSE_DAMAGE_RANGE
SHOOTERS = 3  # enemies that shoot at the same time; ours
PAUSE = 1.0  # seconds between two blows of an enemy; ours
REACH, LEAP = 2.5, 5.0  # metres: from there a blow hits, and from there the leap of an enemy that only has a blade; measured
# The frames of a skill that wait for the server: an enemy leaps, or goes somewhere; a beam; an effect at a place; a bullet;
# and the skill goes on with another phase
LEAPS, GOES, BEAM, THERE, TRANSITION = (
    "NonPlayer" + name for name in ("ActionMotionCtrl", "AddMotion", "Laser", "AddEffectWithPosFrame", "TrackListTransition"))
BULLETS = ("NonPlayerCreateBullet", "NonPlayerSnipe")
SWEEP = "NonPlayerStrafeShoot"  # one frame that shoots all the time, whenever the server says so
WAIT = (LEAPS, GOES, BEAM, THERE, TRANSITION, SWEEP, *BULLETS)
MAIN = "mainTrackList"  # the first phase
MORE = {"Strike2_Fallen_PrimeServitor_Default_MiniBoss": ["MS_Primeservitor_Default_30"],  # skills that only the recording shows
        "Strike2_Fallen_Servitor_Bigmom": ["MS_Primeservitor_Default_0" + n for n in "01346789"],
        "M1_Fallen_Walker_Multi_Parent_Base": ["MS_Walker_Default_" + n for n in ("03", "05", "06", "07", "08", "11", "12", "13", "14", "15")]}
# The Walker's skills, and from how far away it uses them, at least and at most (metres): it stamps, once or twice, or with all legs,
# throws off who is close, fires the big gun, the machine gun or grenades, or sweeps the place with shots. How far a stamp gets is from its
# data, the rest is ours, and so is the choice: left out are a jump that kills, two side steps and what belongs to raids
RANGES = {"MS_Walker_Default_" + n: metres for n, metres in {
    "03": (0.0, 8.0), "05": (0.0, 12.0), "06": (12.0, 60.0), "07": (0.0, 18.0), "11": (0.0, 12.0), "12": (0.0, 12.0), "08": (15.0, 70.0), "13": (0.0, 60.0), "14": (8.0, 60.0), "15": (8.0, 60.0)}.items()}
# The sweep has a shot every 0.06 s, each as strong as a grenade: the live server cannot have sent them all. This is ours
SWEEP_PAUSE, SWEEP_SHARE = 0.3, 0.1  # seconds between two shots; of what the table says that one costs
# An enemy with this passive skill blows itself up. How far that reaches and how long after the last hit it happens is from a
# recording, but nobody was hurt there: that it costs as much as a heavy blow, and half of it at the edge, is ours
BURSTS = {"passiveskill_s15101": "MS_Shank_Exploder_00"}
BLAST, BLAST_DAMAGE, FUSE = 5.0, 150.0, 0.17  # metres; seconds
BLAST_BUFF, BLAST_CID, BLAST_SOUND, BLAST_SHAKE = 1103, 1, 400093, 2000  # what it looks and sounds like (BuffInfo, BoomCamEffect)
SERVER_ONLY = 2  # UConst.WorkFlowDataEventType
# What the result of a strike counts (ResultTypeData): damage to common enemies, elites and bosses (for each rank, see rules),
# health that has come back, and damage taken
DEALT, HEALED, TAKEN = (1001, 1002, 1002, 1002, 1003, 1003), 2002, 3001
FLYERS = "Shank", "Servitor", "Harpy", "Wizard"  # in the names of the prefabs, the tables do not say it
SAFE = 3.0  # seconds after the player has come back in which nothing hurts (PVE_REVIVE_BUFF_DURATION)


@functools.lru_cache(maxsize=None)
def table(name):
    return gate.game_table(name)


def frames(data):
    """The frames of a skill (SunshineData/MonsterSkillData), wherever they are."""
    if isinstance(data, dict):
        if "frameId" in data:
            yield data
        for value in data.values():
            yield from frames(value)
    elif isinstance(data, list):
        for value in data:
            yield from frames(value)


def rules(prefab, scene):
    """How well an enemy fights: a place says it for each rank (numericTier: 1 is a common soldier, 6 a boss)."""
    levels = table("CombatSceneData").get(scene, {}).get("monsterDifficulty", ["1"])
    level = levels[min(prefab.get("numericTier", 1), len(levels)) - 1]
    return table("MonsterDifficultyConfigData").get(prefab.get("DifficultyTemplate"), {}).get(level, {})


def by_rank(prefab, numbers):
    return numbers[min(prefab.get("numericTier", 1), len(numbers)) - 1]


def growth(level):
    """What an enemy of this level has: baseHp and baseSkillAttack, for each rank."""
    return table("MonsterLevelGrowthData").get("1", {}).get(str(level), {})


def health(prefab_id, scene, level):
    """Of an enemy. The places have a factor for it (hpSurvivalMulti1), which we leave out: it counts on what a player has
    made of his weapons by then."""
    prefab = table("BasePrefab/MonsterPrefab").get(prefab_id, {})
    ratio = rules(prefab, scene).get("Property", {}).get("initMaxHpRatio", 1.0)
    return ratio * by_rank(prefab, growth(level).get("baseHp", [100.0]))


def strength(prefab, scene, level):
    """How much more than its bullet or its blade an enemy costs."""
    return ((1 + by_rank(prefab, growth(level).get("baseSkillAttack", [0.0]))) *
            rules(prefab, scene).get("Property", {}).get("initSkillAttackRatio", 1.0) *
            by_rank(prefab, table("CombatSceneData").get(scene, {}).get("attackMulti1", [1.0])))


class Gun:
    """How an enemy shoots."""
    def __init__(self, prefab, scene, level, skill, frame, seconds):
        self.skill, self.frame, self.snipes = skill, frame["frameId"], frame["Type"] == "NonPlayerSnipe"
        conf = rules(prefab, scene)
        self.burst = conf.get("emitNum", [1, 3])  # shots one after the other
        self.warnings = conf.get("warnFireRound", [0, 0])  # bursts that miss on purpose, at the start of a fight
        self.first, self.pause = conf.get("firstEmitInterval", [0.0, 0.0]), conf.get("GlobalCd", 1.5)
        self.interval = [seconds + wait for wait in conf.get("emitInterval", [0.0, 0.0])]
        self.reach = table("WeaponData").get(prefab["weaponIDList"][0], {}).get("absoluteDistance", [0.0, 50.0])[1]
        self.damage = (table("BulletData").get(str(frame.get("bulletID")), {}).get("maxHitDamage", 0.0) *
                       strength(prefab, scene, level))


@functools.lru_cache(maxsize=None)
def gun(prefab_id, scene, level):
    """The gun of an enemy; None if it has none, or if its tables are missing."""
    prefab = table("BasePrefab/MonsterPrefab").get(prefab_id, {})
    for skill in prefab.get("Skill", {}).get("shootSkillID") or []:
        data = table("SunshineData/MonsterSkillData/" + skill)
        for frame in frames(data.get("skillList")):
            if frame.get("Type") in BULLETS:
                seconds = data["skillData"].get("totalTime", {}).get("mainTrackList", 0.25)
                return Gun(prefab, scene, level, skill, frame, seconds)
    return None


def timeline(data):
    """The frames of a skill that the client leaves to the server, each with the seconds until it begins, and how long the
    skill takes. A skill can have several phases (skillList); a transition leads from one to the next."""
    phase, start, parts, times = MAIN, 0.0, [], data.get("skillData", {}).get("totalTime", {})
    for _ in range(4):
        own = sorted(((frame.get("time", 0.0), frame) for frame in frames(data.get("skillList", {}).get(phase))), key=lambda f: f[0])
        end = next((begin for begin, frame in own if frame.get("Type") == TRANSITION), math.inf)
        parts += [(start + begin, frame) for begin, frame in own if frame.get("Type") in WAIT and begin <= end]
        if end == math.inf:
            break
        start, phase = start + end, parts[-1][1]["targetPhase"]
    return parts, start + times.get(phase, 2.0)


class Blow:
    """How an enemy strikes, or does something else that takes a while."""
    def __init__(self, prefab, scene, level, name):
        data = table("SunshineData/MonsterSkillData/" + name)
        self.known = bool(data)  # we have its data (tools/gamedata.py). Otherwise it would be an error for the client
        self.parts, self.seconds = timeline(data)
        self.shoots = data.get("skillData", {}).get("Type") == "MonsterShootSkillMeta"  # it is a kind of shot for the client
        self.workflow = data.get("skillData", {}).get("workflow")  # a script that only the live server had
        self.damage = {frame["frameId"]: event["damageData"]["avatarRatio"] * strength(prefab, scene, level)  # of each hit
                       for frame in frames(data.get("skillList"))
                       for event in frame.get("trigger_event", []) if event.get("event") == 1}
        far = not prefab["Skill"].get("shootSkillID") and any(
            frame["Type"] == LEAPS and frame["duration"] > 0.7 for _, frame in self.parts)
        self.reach = max((frame.get("radius", 30.0) for _, frame in self.parts if frame["Type"] == BEAM), default=LEAP if far else REACH)
        self.least = 0.0  # metres: it is not for a player who is nearer
        if name in RANGES:
            self.least, self.reach = RANGES[name]
            for _, frame in self.parts:  # these have their damage where that of a gun is
                if frame["Type"] in (SWEEP, *BULLETS):
                    self.damage.setdefault(frame["frameId"], table("BulletData").get(str(frame.get("bulletID")), {}).get("maxHitDamage", 0.0) *
                                           strength(prefab, scene, level) * (SWEEP_SHARE if frame["Type"] == SWEEP else 1.0))


@functools.lru_cache(maxsize=None)
def skills(prefab_id, scene, level, names):
    """These skills of an enemy, by name."""
    prefab = table("BasePrefab/MonsterPrefab").get(prefab_id, {})
    return {name: Blow(prefab, scene, level, name) for name in names}


@functools.lru_cache(maxsize=None)
def named(prefab_id):
    """The names of the skills of an enemy (MonsterSkillData): his blows, and those that shoot."""
    skill = table("BasePrefab/MonsterPrefab").get(prefab_id, {}).get("Skill", {})
    burst = [BURSTS[name] for name in skill.get("passiveSkills") or [] if name in BURSTS]
    return (*(skill.get("meleeSkills") or []), *burst, *MORE.get(prefab_id, [])), tuple(skill.get("shootSkillID") or [])


def blows(prefab_id, scene, level):
    """What an enemy can do to the player besides shooting: his blows, and the beam that some have instead of a gun."""
    found, beams = (skills(prefab_id, scene, level, names) for names in named(prefab_id))
    return {**found, **{name: blow for name, blow in beams.items() if any(frame["Type"] == BEAM for _, frame in blow.parts)}}


@functools.lru_cache(maxsize=None)
def weak_spots(prefab_id):
    """Where a precise shot hurts an enemy more: name (MonsterWeakSpotData) -> its data."""
    model = table("BasePrefab/MonsterPrefab").get(prefab_id, {}).get("Property", {}).get("charid")
    names = table("BaseModel").get(str(model), {}).get("Conf", {}).get("bodyPartList", [])
    return {name: spot for name in names if (spot := table("MonsterWeakSpotData").get(name))}


def spot(prefab_id, part):
    """The weak spot that this part of an enemy belongs to (KEY_HIT_PART), or None."""
    return next((name for name, data in weak_spots(prefab_id).items() if part == name or part in data["activeBoneList"]), None)


def weapon(weapon_id):
    """The numbers of a weapon of the player: those of the gun ("Weapon") and of what it shoots ("Bullet")."""
    perk = table("FixPerkData").get(str(table("WeaponData").get(weapon_id, {}).get("fixPerkPropID")), {})
    return perk.get("Weapon", {}), perk.get("Bullet", {})


@functools.lru_cache(maxsize=None)
def explodes(bullet):
    """Whether this is a grenade or a rocket."""
    return bool(table("BulletData").get(str(bullet), {}).get("hitExplode"))


def better(weapon):
    """How much more damage a weapon does with its gear level and its stars (WeaponListItemData._GetBulletDamageF)."""
    quality = str(table("ItemData").get(str(table("WeaponData").get(weapon["weaponID"], {}).get("itemID")), {}).get("quality", 3))
    level, star = weapon.get("level", 1), table("WeaponStarAcquisitionData").get(quality, {}).get(str(weapon.get("enhanceLevel", 0)), {})
    more = star.get("weaponDamageIncRate" if level <= 80 else "seasonWeaponDamageIncRate", 0)
    return table("WeaponLevelAttr").get(quality, {}).get(str(level), {}).get("incValue", 1.0) * (1 + more)


def magazine(weapon_id):
    """Bullets: loaded, and in reserve. maxBulletNum says how many magazines that is together; the weapons without it
    never run dry in the client's eyes, and get ten in reserve, as in the recording of the first mission."""
    arm, _ = weapon(weapon_id)
    size = int(arm.get("capacity", 30))
    return size, math.ceil(size * (arm.get("maxBulletNum") or 11)) - size


class Combat:
    """The fights of a session's player."""
    def __init__(self, session):
        self.session = session
        self.numbers, self.bullets = itertools.count(1), {}  # number -> who has shot it
        self.enemies = []  # those that have seen the player
        self.life, self.full, self.recovery = {}, {}, {}  # hp and shield: now, at most, back in a second
        self.defence, self.skill, self.bonuses, self.more = 0, 0, collections.Counter(), 0.0  # see grow
        self.hurt = 0.0  # when the player was hit last
        self.dead, self.killer = False, None  # killer: the enemy, and its skill
        self.back = None  # where the player comes back: position, yaw
        self.depth = -math.inf  # below it the player has fallen out of the place

    @property
    def scene(self):
        """CombatSceneData, how hard this place is; the client asks for it too (combatSceneId of each enemy)."""
        dungeon = table("DungeonData").get(str(self.session.dungeon), {}) if self.session.dungeon else {}
        return self.session.strikes.scene or self.session.nine.scene or dungeon.get("combatSceneId") or SCENES.get(
            self.session.spaceno // 100, "default")

    @property
    def level(self):
        """Of the enemies: in the open world that of the player (ours). A strike or a mission has a certain one, or that of the player as far
        as it allows it (CombatSceneData)."""
        mine, scene = self.session.avatar.get("teamLevel", 1), table("CombatSceneData").get(self.scene, {})
        if not self.session.dungeon:
            return mine
        if not scene.get("dynamicLevel", True) and scene["level"][0] <= HIGHEST:
            return scene["level"][0]
        return max(scene.get("minMonsterLevel", 1), min(scene.get("maxMonsterLevel", HIGHEST), mine))

    def arrive(self):
        """In a new place nothing hurts for a moment, either."""
        self.bullets.clear()
        self.session.abilities.leave()
        self.watch([])
        self.depth = table("SpaceData").get(str(self.session.spaceno), {}).get("fallDeadHeight", -math.inf)
        self.stand_up(self.session.yaw)

    def props(self):
        """The health of the player, at the login and with a new team level."""
        self.recover(self.session.characters.role)
        self.life = {}
        return self.grow()

    def grow(self):
        """How strong the player is now: the numbers of his team level, and what his artifacts add. Returns what the client
        shows of it."""
        level, more = table("RoleTeamLevelData").get(str(self.session.avatar.get("teamLevel", 1)), {}), self.session.artifacts.artifact_class()
        hp, shield = float(level.get("baseHp", 250)), float(level.get("baseShield", 500))
        self.bonuses, self.more = self.session.artifacts.bonuses(), more.get("addDamage", 0.0)
        self.defence, self.skill = level.get("baseDefence", 0) + more.get("addDefence", 0), level.get("baseAbility", 0)
        self.full = {"hp": (hp + more.get("addHp", 0)) * (1 + self.bonuses[artifacts.HEALTH]),
                     "shield": (shield + more.get("addShield", 0)) * (1 + self.bonuses[artifacts.SHIELD])}
        self.life = {name: min(self.life.get(name, most), most) for name, most in self.full.items()}
        # finalValue: without it the client divides by 0 when the health changes
        return {**self.life, "maxhp": hp, "maxshield": shield, "finalValue": {"maxHP": self.full["hp"], "maxShield": self.full["shield"]}}

    def force(self, element, *kinds):
        """How much more than its number something of the player's hurts, thanks to his artifacts. That the bonuses for a hit are
        added up, and that the artifact class counts on top of them, is ours."""
        return (1 + sum(self.bonuses[kind] for kind in (*kinds, artifacts.ELEMENTS.get(element)))) * (1 + self.more)

    def skilled(self, place):
        """The same for an ability, which grows with his skill strength, too (Overview page). place: Abilities.place."""
        kind = {"superAbility": artifacts.SUPERS, "activeSkill_1": artifacts.SIGNATURE, "activeSkill_2": artifacts.SIGNATURE}.get(place)
        element = table("RoleData").get(self.session.characters.role, {}).get("elementType")
        return (1 + self.skill / SKILL) * self.force(element, artifacts.ABILITIES, kind)

    def toughness(self, enemy):
        """How much of a hit gets through to him: his defence (the constants are the game's, the formula is ours) and his artifacts."""
        away = math.dist(self.session.position, enemy.pos)
        less = self.bonuses[artifacts.FAR] if away > FAR else self.bonuses[artifacts.CLOSE] if away < NEAR else 0.0
        return (1 - self.defence / (self.defence + DEFENCE_LEVEL * self.level + DEFENCE)) * (1 - self.bonuses[artifacts.TOUGH]) * (1 - less)

    def recover(self, role):
        """Every character has his own pace."""
        role = table("RoleData").get(role, {})
        self.recovery = {"hp": role.get("hpAutoRecover", 50.0), "shield": role.get("shieldAutoRecover", 125.0)}

    # ---- the enemies ----
    def watch(self, enemies):
        """These enemies have seen the player: the client reports what their bullets hit."""
        self.enemies = enemies
        self.session.set_props(self.session.avatar_id, {"SkillLite_assistReportList": [e.eid.decode() for e in enemies]})

    def shoot(self, enemy, away, now):
        """The next shot of an enemy that sees the player, when it is time for one."""
        gun = enemy.gun
        if gun is None or now < enemy.shoots or away > gun.reach:
            return
        if enemy.shot == enemy.shots:  # the next burst
            if sum(e.shot < e.shots and now < e.shoots + 2 for e in self.enemies) >= SHOOTERS:
                return
            enemy.shot, enemy.shots, enemy.warns = 0, random.randint(*gun.burst), enemy.warnings > 0
            enemy.warnings -= 1
            enemy.shoots = now + random.uniform(*gun.first)
            if enemy.shoots > now:
                return
        enemy.shot += 1
        enemy.shoots = now + (random.uniform(*gun.interval) if enemy.shot < enemy.shots else gun.interval[1] + gun.pause)
        number, player = next(self.numbers), self.session.avatar_id.decode()
        self.bullets[number] = enemy, gun.damage, gun.skill
        self.bullets.pop(number - 100, None)  # long gone
        self.session.entity_call("State.HandleFromRPC", STATE_SHOOT, {
            "skillID": gun.skill, "rseed": random.randrange(1 << 30), "targetID": player}, eid=enemy.eid)
        self.session.entity_call("Skill.RpcSkillTimelineAction", {
            "frameID": gun.frame, "skillID": gun.skill, "harmID": str(number), "cidList": [{KEY_ID: number}],
            "maxCount": enemy.shots, "curCount": enemy.shot, "isWarnFire": enemy.warns,
            **({"entityIDList": [player]} if gun.snipes else {"entitiesInfo": {player: {"visible": True}}})}, eid=enemy.eid)

    def blow(self, enemy, away, now):
        """The skill of a blow with which an enemy can hit the player now, or None."""
        skills = [skill for skill, blow in enemy.blows.items() if blow.known and blow.least <= away < blow.reach]
        return random.choice(skills) if skills and now > enemy.shoots else None

    def strike(self, enemy, skill, now, to=None, up=0.0):
        """An enemy strikes at the player. to: where a skill takes it, so far above this point."""
        blow, number, player, stamp = enemy.blows[skill], str(next(self.numbers)), self.session.avatar_id.decode(), time.time()
        enemy.shoots = now + blow.seconds + PAUSE
        goal = {"targetPos": list(to)} if to else {}
        above = {"targetPos": [to[0], to[1] + up, to[2]]} if to else {}
        if blow.workflow:
            key = "skill_" + skill
            self.session.set_attr(enemy.eid, ["WorkFlow_workflowData", key], {
                "workflowKey": key, "workflowName": blow.workflow, "eventType": SERVER_ONLY}, gate.PROP_AMAP)
        enemy.strike += [
            (now, "State.HandleFromRPC", STATE_SHOOT if blow.shoots else STATE_STRIKE, {
                "skillID": skill, "harmID": number, "rseed": random.randrange(1 << 30), "meleeCid": next(self.numbers),
                "targetID": player, "timeStamp": stamp, "enterTimeStamp": stamp, **goal}),
            (now + blow.seconds, "State.HandleFromRPC", STATE_STRUCK, {"skillID": skill})]
        for begin, frame in blow.parts:
            what, start, call = frame["Type"], now + begin, {"frameID": frame["frameId"], "skillID": skill, "harmID": number}
            if what == SWEEP:
                shots = int(frame["duration"] / SWEEP_PAUSE)
                enemy.strike += [(start + i * SWEEP_PAUSE, self.fire, enemy, skill, call, blow.damage.get(frame["frameId"], 0.0), shots, i + 1)
                                 for i in range(shots)]
                continue
            more = ({"targetID": player} if what == LEAPS else above if what == GOES else goal if what == THERE else
                    {"entityIDList": [player], "cid": next(self.numbers)} if what == BEAM else {})
            if what in BULLETS:
                enemy.strike.append((start, self.fire, enemy, skill, call, blow.damage.get(frame["frameId"], 0.0)))
                continue
            enemy.strike.append((start, "Skill.RpcSkillTimelineAction", {**call, **more}))
            if what == TRANSITION:
                enemy.strike.append((start, "Skill.RpcSyncJumpTrackGroup", MAIN, frame["frameId"], *[frame["targetPhase"]] * 2))
            elif what in (LEAPS, GOES, BEAM):
                enemy.strike.append((start + frame["duration"], "Skill.RpcSkillTimelineAction", {**call, "isEnd": True}))
            if what == GOES and to:
                enemy.strike.append((start + frame["duration"], self.session.enemies.put, enemy, above["targetPos"]))
        if skill in BURSTS.values():
            enemy.strike.append((now + blow.seconds, self.burst, enemy))
        enemy.strike.sort(key=lambda call: call[0])

    def pose(self, enemy, skill, seconds, now):
        """A skill that is only a movement."""
        stamp = time.time()
        enemy.strike = [(now, "State.HandleFromRPC", STATE_STRIKE, {
            "skillID": skill, "harmID": str(next(self.numbers)), "rseed": random.randrange(1 << 30), "meleeCid": next(self.numbers),
            "targetID": self.session.avatar_id.decode(), "timeStamp": stamp, "enterTimeStamp": stamp}),
            (now + seconds, "State.HandleFromRPC", STATE_STRUCK, {"skillID": skill})]

    def fire(self, enemy, skill, call, damage, shots=1, shot=1):
        """A bullet of a skill."""
        number, player = next(self.numbers), self.session.avatar_id.decode()
        self.bullets[number] = enemy, damage, skill
        self.session.entity_call("Skill.RpcSkillTimelineAction", {
            **call, "cidList": [{KEY_ID: number}], "maxCount": shots, "curCount": shot, "isWarnFire": False, "entityIDList": [player],
            "entitiesInfo": {player: {"visible": True}}}, eid=enemy.eid)

    def interrupt(self, enemy):
        """An enemy breaks off its blow."""
        skill = next((call[3]["skillID"] for call in enemy.strike if call[1:3] == ("State.HandleFromRPC", STATE_STRUCK)), None)
        enemy.strike.clear()
        if skill:
            self.session.entity_call("State.HandleFromRPC", STATE_STRUCK, {"abortSkill": True, "skillID": skill}, eid=enemy.eid)

    def go_on(self, enemy, now):
        """The parts of its blow whose time has come."""
        while enemy.strike and enemy.strike[0][0] <= now:
            _, what, *args = enemy.strike.pop(0)
            if callable(what):
                what(*args)
            else:
                self.session.entity_call(what, *args, eid=enemy.eid)

    def burst(self, enemy):
        """An exploding Shank goes off, because it is at the player or because he has shot it."""
        eid, end = enemy.eid, {"type": 0, "dir": 0, "zone": "", "elementType": 0, "pos": list(enemy.pos)}
        if enemy.strike:
            enemy.strike.clear()
            self.session.entity_call("State.HandleFromRPC", STATE_STRUCK, {"abortSkill": True, "skillID": BURSTS[enemy.bursts]}, eid=eid)
        self.session.monsters[eid] = 0.0
        self.session.set_props(eid, {"hp": 0.0})
        self.session.entity_call("State.Handle", STATE_LAST_WORDS, end, eid=eid)
        self.session.entity_call("Audio.PlaySkillEventByServer", BLAST_SOUND, eid=eid)
        self.session.set_attr(eid, ["BuffLite_syncBuffData", BLAST_CID], {
            "buffID": BLAST_BUFF, "stackNum": 1, "casterID": eid.decode(), "cid": BLAST_CID, "buffLevel": 1}, gate.PROP_AMAP)
        asyncio.get_running_loop().call_later(FUSE, self.blast, enemy, end)
        self.session.beaten(eid)

    def blast(self, enemy, end):
        """It hurts the player if he is near, and sets off the others."""
        if enemy.eid not in self.session.monsters or self.session.position is None:
            return
        self.session.entity_call("Behavior.HandleWFExplodeShake", BLAST_SHAKE, end["pos"], BLAST, 2.0, eid=enemy.eid)
        self.session.entity_call("State.Handle", STATE_DIE, {**end, "dir": 4}, eid=enemy.eid)
        asyncio.get_running_loop().call_later(6, self.session.remove_entity, enemy.eid)
        for other in self.session.enemies.alive():
            if other.bursts and math.dist(other.pos, enemy.pos) < BLAST:
                self.session.damage(other.eid, {}, self.session.monsters[other.eid])
        away = math.dist(self.session.position, enemy.pos)
        if away < BLAST and enemy.in_sight:
            prefab = table("BasePrefab/MonsterPrefab").get(enemy.prefab_id, {})
            self.wound(enemy, BLAST_DAMAGE * (1 - away / BLAST / 2) * strength(prefab, self.scene, self.level), enemy.bursts)

    def struck(self, eid, skill, frame, hits):
        """The client reports whom a blow has hit."""
        enemy, sparrow = self.session.enemies.find(eid), self.session.sparrow
        if enemy and skill in enemy.blows:
            reached = {(hit.get("targetID") or "").encode() for hit in hits}
            for whom in [who for who, at in ((self, self.session.avatar_id), (sparrow, sparrow.eid)) if at in reached]:
                whom.wound(enemy, enemy.blows[skill].damage.get(frame, 0.0), skill)

    # ---- the player ----
    def show(self, **life):
        self.life.update(life)
        self.session.set_props(self.session.avatar_id, life)

    def heal(self, amount):
        amount *= 1 + self.bonuses[artifacts.HEALING]
        if amount and not self.dead and time.monotonic() > self.session.prey.sick and self.life["hp"] < self.full["hp"]:
            self.session.strikes.counts[HEALED] += min(amount, self.full["hp"] - self.life["hp"])
            self.show(hp=min(self.full["hp"], self.life["hp"] + amount))

    def hit(self, number, whom=None):
        """A bullet of an enemy has hit the player. whom: or his Sparrow."""
        if bullet := self.bullets.pop(number, None):
            (whom or self).wound(*bullet)

    def wound(self, enemy, damage, skill):
        """What a hit costs the player. The shield catches it first. enemy: None if it is the ground that hurts him."""
        now = time.monotonic()
        if self.dead or now < max(self.hurt, self.session.reads):
            return
        harder = 1.0
        if enemy:
            harder = (self.toughness(enemy) * self.session.cordon.harder()[1] * self.session.nine.harder * self.session.prey.harder(enemy)
                      * self.session.leviathan.harder)
        self.hurt, damage = now, damage * self.session.abilities.guard * self.session.nine.gifts.guard * harder
        caught = min(self.life["shield"], damage * SHIELD_RATE)
        left = damage - caught / SHIELD_RATE
        self.session.strikes.counts[TAKEN] += caught + min(self.life["hp"], left * HEALTH_RATE)
        if 0 < self.life["shield"] <= caught:
            self.session.nine.gifts.broken()
        self.show(shield=self.life["shield"] - caught, hp=max(0.0, self.life["hp"] - left * HEALTH_RATE))
        if self.life["hp"] <= 0:
            # back to the last checkpoint of the mission, or to where no enemy saw him
            self.die(enemy and (enemy, skill), self.session.back or (self.session.enemies.safe, self.session.yaw))

    def strength(self, mine, explosion, prefab_id, hit, share=1.0, closed=()):
        """What a hit of the player's weapon costs an enemy, and whether it was a precise one. mine: the weapon's record; share: of a
        blow with a sword; closed: weak spots that are none now."""
        _, bullet = weapon(mine["weaponID"])
        kind = artifacts.POWER if self.session.slot == "energy" else artifacts.PRIMARY
        part, away = hit.get(KEY_HIT_PART), math.dist(self.session.position, hit.get(KEY_HIT_POS) or self.session.position)
        weak = not explosion and any(part == name or part in spot["activeBoneList"] for name, spot in weak_spots(prefab_id).items()
                                     if spot["isWeak"] and name not in closed)
        grown = (better(mine) * share * self.force(table("WeaponData").get(mine["weaponID"], {}).get("elementType"), kind)
                 * (1 + self.session.weaponry.extra(mine, prefab_id, away, weak, explosion)))
        if explosion:
            return bullet.get("maxExplosiveDamageMonster", 0.0) * grown, False
        amount = bullet.get("maxHitDamageMonster", 25.0) * grown
        near, far = bullet.get("hitRange", 0.0), bullet.get("maxDecayRange", 0.0)
        if near < far and away > near:  # CombatUtils._CalcWeaponHitDistanceRatio
            least = bullet.get("minDamageRatio", 1.0)
            amount *= max(least, 1 - (away - near) * (1 - least) / (far - near))
        return amount * (bullet.get("hitRatio", 1.0) if weak else 1.0), weak

    def tick(self, now):
        """Ten times a second: health and shield come back."""
        if self.dead or not self.life or not self.session.arrived:
            return
        if self.session.position[1] < self.depth and not self.session.watching:
            self.fall(*self.session.way_back())
            return
        pace = {"hp": 1 + self.bonuses[artifacts.RECOVERY], "shield": 1.0}
        more = {name: min(self.full[name], self.life[name] + self.recovery[name] * pace[name] * 0.1)
                for name, after in (("hp", HEALTH_AFTER), ("shield", SHIELD_AFTER * self.session.nine.gifts.rested))
                if self.life[name] < self.full[name] and now - self.hurt > after and (name != "hp" or now > self.session.prey.sick)}
        if more:
            self.show(**more)

    def fall(self, position, yaw):
        """The player has fallen into an abyss, or drowned. He comes back there. During a film the ground can be gone: that does not count."""
        if not self.dead and self.session.arrived and not self.session.watching:
            self.show(hp=0.0, shield=0.0)
            self.die(None, (position, yaw))

    def die(self, killer, back):
        self.dead, self.killer, self.back = True, killer, back
        self.bullets.clear()
        self.session.abilities.leave()
        self.session.strikes.drop()
        self.session.leviathan.fallen()
        self.session.trove.fallen()
        self.session.nine.died()
        self.session.fishing.put_away()
        self.session.sparrow.send_away()
        # DieActionInfoKey: without type, dir, zone and elementType DeadState fails. The client loads the surroundings
        # of rebornPosition while it counts down
        self.session.entity_call("State.Handle", STATE_DIE, {
            "fromEntityID": killer[0].eid.decode() if killer else "", "fallDead": killer is None, "rebornPosition": list(back[0]),
            "type": 0, "dir": 0, "zone": "", "elementType": 0}, eid=self.session.avatar_id)

    def report(self):
        """The screen of the dead asks who it was: the enemy (MonsterPrefab) and its skill, or nobody."""
        enemy, skill = self.killer or (None, None)
        who = {"skillID": skill, "elementType": 0, "killerInfo": {"id": enemy.prefab_id}} if enemy else {}
        self.session.entity_call("Revive.SyncDeadInfo", {"pve": True, **who}, eid=self.session.avatar_id)

    def revive(self):
        """The player has tapped the screen: back on his feet."""
        if self.dead and not self.session.strikes.over:
            position, yaw = self.back
            self.session.teleport(position, yaw)
            self.stand_up(yaw)

    def wake(self):
        """He leaves the place dead."""
        if self.dead:
            self.stand_up(0.0)

    def stand_up(self, yaw):
        self.hurt = time.monotonic() + SAFE
        if self.dead:
            self.dead, self.killer = False, None
            self.show(**self.full)
            self.session.entity_call("State.Handle", STATE_REBORN, {"direction": yaw, "pitchAngle": 0.0}, eid=self.session.avatar_id)
