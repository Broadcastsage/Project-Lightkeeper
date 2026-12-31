"""Strikes (issue #65, docs/strikes.md): dungeons with objectives, waves of enemies, doors, a boss and a chest.

The client has a level script for each: what stands in the strike, and where. Its course was known to the live server alone:
which group of enemies comes when, who belongs to it, and when a door opens. COURSES has the course of the strikes that we
have a recording of. The names in it are those of the level script, which has the places (runtime/levels, made by
tools/gamedata.py from the user's own copy)."""
import collections
import functools
import itertools
import json
import math
import os
import random
import time

import bootcamp
import bots
import bounties
import bulwark
import combat
import cordon
import crew
import enemies
import fireteams
import gate
import ironbar
import legacy
import leviathan
import matches
import medley
import missions
import prey
import prologue
import rewards
import rivals
import social
import training
import trove

JUMPS, WALKS = 3, 4  # UConst.BornInfo: an enemy goes to an edge and jumps down, or walks through a door
OPEN, SHUT = 1, 0  # Status_state of an EffectDoor
READY, DONE = 1 << 20, 3 << 20  # Status_state of a terminal (InteractEntityState): it can be used, or not any more
CARRY = "10001"  # SkillLiteTransformData: the player carries an orb. It is a weapon that he holds instead of his own
HAND = "temporary_weapon"  # its slot
CLOSED, OPENED = 2 << 16, 3 << 16  # Status_state of a chest
FILM = 60.0  # seconds after which the strike begins even if the client does not say that the film is over
HAVEN, LEAVE = 100101, 220.0  # the space; seconds until the client leaves a strike by itself
FAR = 40.0  # metres: the player would not see a chest that is farther away
AWAY = 100.0  # metres from the chest: another player of the mission gets what is in it at once. Ours
IDLE, MATCHING, CONFIRMING, STARTING, PLAYING, FOUND = 0, 1, 2, 4, 5, 12  # UConst.ActivityStateEnum
FEW, ENOUGH = 1, 3  # UConst.MatchStatus: how many others want to play. With few, the client asks whether to post something
CONFIRM = 15.0  # seconds that the player has to say that he is ready
SEARCH = {"confirmTime": 0.0, "matchCount": 0, "isMatchStart": 0, "avatarState": {}, "confirmDict": {}}  # there is none (Match_...)
NOT_OPEN = 15  # MatchStatusCode.GAMEPLAY_TIME_LOCK
# Metres around the middle of an area: so near is a player who has come there. The client does not have the sizes. These are
# from the recording, by where the player was when it happened, the usual one and that of radar_b1_show are ours
RANGE, HEIGHT = 10.0, 12.0
WIDE = {"radar_b1_show": (20.0, 12.0), "radar_b1_5": (23.5, 12.0), "radar_b1_2_4": (12.0, 12.0), "radar_toB3": (20.0, 12.0),
        "boss表演雷达": (11.0, 12.0), "Radar_L4start": (25.0, 25.0),
        "伤害电流": (30.0, 8.0), **{f"伤害毒水{i}": (45.0, 10.0) for i in range(1, 8)}}
PATIENCE = 5.0  # seconds that a step without a way to go waits for him at such an area at least; ours
HURT = 150.0  # what the floor of a "hurts" area costs every half second. It is ours

FALLEN = "Common_Fallen_"
DREG, DREG2, SHANK = FALLEN + "Dreg_Pistol_Normal", FALLEN + "Dreg_Pistol_Elite", FALLEN + "Shank_Pistol_Normal"
SNIPER, VANDAL = FALLEN + "Vandal_WireRifle_Elite", FALLEN + "Vandal_Rifle_Elite"
HEAVY, EXPLODER, FLYER = FALLEN + "HeavyShank_Turret_Elite", FALLEN + "Shank_Exploder_Normal", FALLEN + "Shank_Sniper_Elite"
WELDER = FALLEN + "Captain_MoltenWelder_Elite"
BOSS, GUARD = "Strike2_Fallen_Servitor_Bigmom", "Strike2_Fallen_Servitor_Order"

# The course of a strike, one step after another. A step is over
#   go       when the player has come to this area,
#   orbs     when so many orbs are in their terminals,
#   seconds  after this time,
#   boss     when he is dead,
#   or without any of them when the enemies of this step are dead, but for so many ("left"), and these groups ("until").
# What it has besides:
#   text, title  the objective and its heading, by the text ID of the client, which has them in its language
#   count        the objective has a counter: one for each of these when it is dead: names of groups, or () for all enemies
#                of this step. With orbs, the counter shows those
#   back         where the player comes back
#   music        this part of the music
#   enemies      groups of enemies that come: (name, prefab, how many, when[, edge], seconds]). seconds: so long it takes
#                them to arrive from where the level script lets them start; edge: from there they jump. Without seconds they
#                are just there.
#   events       other things that happen: (when, what, ...). what is a method of Strikes
# when: None is now, a number the seconds since the step began, a name the area the player comes to, a tuple of names: when
# these groups have come and are dead.
FIGHT, DEEPER = "TID_ReusableTerms_8Q", "TID_ReusableTerms_bW"


def slows(acceleration, slowest, fastest):
    """The properties of a BufferZoneEntity, in m/s and m/s²: air that slows down who falls."""
    return {"Speeds": [{"acceleration": acceleration, "dir": [0, 1.0, 0], "minSpeed": slowest, "maxSpeed": fastest}]}


COURSES = {300301: {"script": "JSS2", "start": "出生点 0000", "music": "music_strike2", "boss": [BOSS, GUARD],
                    # where the floor hurts, and until which step: the electric lid of the shaft, and poisoned water at its bottom
                    "hurts": [("伤害电流", 11), *((f"伤害毒水{i}", 99) for i in range(1, 8))], "steps": [
    {"text": "TID_ETS_JSS2.Strike2_L1_NOD.3YZnDakctxoRC3WKUKGpMb", "title": FIGHT, "music": "play_strike2_section_01",
     "back": "阶段复活点_00起点", "go": "任务用雷达1",
     "events": [(None, "door", "EffectDoor 0112", SHUT), (None, "door", "EffectDoor入口", OPEN), (None, "door", "EffectDoor出口", SHUT),
                (None, "make", "GuideUIMgrEntity", "指引图标控制器", {"Status_state": 2}), (None, "pads")],
     "enemies": [("守门队长", "Strike2_Fallen_Captain_Rifle_Head", 1, None), ("门口dreg1", DREG, 1, None),
                 ("门口dreg2", DREG, 1, None), ("门口dreg3", DREG, 1, None)]},
    {"text": "TID_ETS_JSS2.Strike2_L1_NOD.HqkP47YGvyEGHcfigMbmVE", "title": FIGHT, "back": "阶段复活点_01大厅前",
     "until": ("守门队长",), "left": 4,
     "enemies": [("_B0_勇士1", SNIPER, 1, "radar_b1_show", 3.8), ("_B0填充飞机L", SHANK, 4, "radar_b1_show", 3.6),
                 ("_B0填充飞机R", SHANK, 3, "radar_b1_show", 4.0)]},
    {"text": "TID_ETS_JSS2.Strike2_L1_NOD.TvEShB2ZfcvMjABisxrxgb", "title": FIGHT, "music": "play_strike2_section_02",
     "back": "阶段复活点_03走廊起始", "go": "radar_b1_5", "events": [(None, "door", "EffectDoor 0112", OPEN)],
     "enemies": [("_B1表演用飞机", SHANK, 3, "radar_b1", 6.0), ("_B1填充小怪", DREG2, 3, "radar_b1", 3.5)]},
    {"text": "TID_ETS_JSS2.Strike2_L1_NOD.uPxeY9SAhwLrZV4DNFWxXV", "title": FIGHT, "music": "play_strike2_section_03",
     "back": "阶段复活点_04装卸间", "events": [(None, "door", "EffectDoor_装卸间", SHUT)],
     "until": ("_B1上层勇士", "_B1上层锚点飞机1", "_B1上层勇士替换", "_B2楼梯1层狙击", "_B2楼梯2层狙击"), "left": 4,
     "enemies": [("_B1上层勇士", SNIPER, 1, 3, (19.6, -17.1, 5.0), 1.8), ("_B1上层锚点飞机1", HEAVY, 1, 3, (-2.2, -28.7, 12.7), 7.2),
                 ("_B1上层勇士替换", SNIPER, 1, 3, (19.7, -20.3, 4.2), 2.0),
                 ("_B2楼梯1层狙击", SNIPER, 1, 16, (19.1, -12.3, -13.3), 1.5), ("_B2楼梯2层狙击", SNIPER, 1, 16, (18.6, -12.8, -14.5), 1.5),
                 ("_B2跳跳乐飞机1", SHANK, 2, 17, (10.4, -12.1, -22.8), 4.1), ("_B2跳跳乐飞机3", SHANK, 2, 21, (-8.5, -12.2, 17.5), 5.6)]},
    {"text": "TID_ETS_JSS2.Strike2_L1_NOD.i7EQMpp8GXuBft9qUzizvc", "title": DEEPER, "music": "play_strike2_section_04",
     "go": "radar_b1_3", "events": [(None, "door", "EffectDoor_装卸间", None)],
     "enemies": [("_B1通风口末端dreg", DREG, 1, "radar_b1_2_4"), ("_B1_通风口末端dreg2", DREG, 2, "radar_b1_2_4")]},
    {"text": "TID_ETS_JSS2.Strike2_L2_NOD.trsUnsKgLRG8DKvLmxfy9S", "title": DEEPER,
     "back": "阶段复活点_05通风管结束", "go": "机房BGM雷达"},
    {"text": "TID_ETS_JSS2.Strike2_L2_NOD.utLtkZ8PXsdbiATPkFB53X", "title": FIGHT, "music": "play_strike2_section_05",
     "back": "阶段复活点_06机房前", "left": 1,
     "enemies": [("爆炸堕落者侦察机", EXPLODER, 1, None, (4.0, -34.0, 96.3), 2.1),
                 *((f"爆炸堕落者侦察机{i}", EXPLODER, 1, None, edge, 2.1) for i, edge in enumerate((
                     (13.2, -34.4, 90.9), (9.2, -34.4, 93.6), (36.1, -34.2, 151.7), (43.7, -33.3, 147.1), (38.3, -34.3, 150.5)), 1)),
                 ("_B3飞机L1", FLYER, 1, None, (31.5, -37.8, 104.5), 9.6), ("_B3飞机L2", FLYER, 1, None, (31.5, -37.8, 104.5), 9.6),
                 ("_B3飞机R1", FLYER, 1, None, (43.4, -38.1, 124.0), 7.9), ("_B3飞机R2", FLYER, 1, None, (43.4, -38.1, 124.0), 8.3),
                 ("_B3机房heavyshank", HEAVY, 1, 1, (39.4, -41.3, 99.7), 5.7),
                 ("_B3右侧杂兵", WELDER, 1, 10, (49.0, -41.5, 118.0), 4.5), ("_B3左侧杂兵", WELDER, 1, 10),
                 ("_B3勇士R1", SNIPER, 1, 10, (53.5, -41.5, 128.7), 3.3), ("_B3勇士L1", VANDAL, 1, 10, (32.2, -40.2, 93.0), 4.0),
                 ("_B3机房大魔眼", "Strike2_Fallen_PrimeServitor_Default_MiniBoss", 1, 12)]},
    {"text": "TID_ETS_JSS2.Strike2_L2_NOD.ryk8ZwUehPH8srtYMW8QWa", "title": DEEPER, "music": "play_strike2_section_06",
     "back": "阶段复活点_07机房", "go": "radar_toB3",
     "events": [(None, "door", "EffectDoor入口", OPEN), (None, "door", "EffectDoor出口", OPEN)]},
    # the room around the upper end of the shaft. The boss hangs in the middle, two terminals keep him there
    {"text": "TID_ETS_JSS2.Strike2_L3_NOD.ptfDUsdcWhrXVxtgAbmELf", "back": "阶段复活点_08c型前", "go": "boss表演雷达",
     "title": "TID_ETS_JSS2.Strike2_L3_NOD.ptfDUsdcWhrXVxtgAbmELf.Data.nodeTitle",
     "events": [(None, "boss_comes", "X7乙太魔眼_Boss", BOSS), (None, "make", "ArtModelMgrEntity", "场景对象管理器"),
                # what binds him, and the floor of the room. The real one replaces that of the scene, as it can open
                (None, "make", "InteractEntity", "以太链接标点", {"Interact_open": 0, "Status_state": DONE}),
                (None, "link", "连线特效管理对象"),
                *((None, "make", "SceneEffect", name) for name in ("连线起始特效", "连线末端特效", "电流1")),
                (None, "make", "AnimationEntity", "动画播放器1", {"charid": "s3126", "platformIdx": 1}),
                (None, "hide", "jia_building_circledevice003_c1_001"),
                (None, "turn", "JSS2_B3_Board_1", "down"), (None, "turn", "JSS2_B3_Board_2", "down"),
                (None, "terminal", "传输终端左", "左侧"), (None, "terminal", "传输终端右", "右侧")]},
    {"text": "TID_ETS_JSS2.Strike2_L3_NOD.gTEaYArvn3pZdwmKHmjHEH", "title": FIGHT, "music": "play_strike2_section_07",
     "enemies": [("翁布里克斯的侍者L", "Strike2_Fallen_Servitor_Elite_L", 1, 4),
                 ("翁布里克斯的侍者R", "Strike2_Fallen_Servitor_Elite_R", 1, 4),
                 ("_C1层狙击飞机L", FLYER, 2, 2, (-21.1, -46.0, 50.0), 4.6), ("_C1层狙击飞机R", FLYER, 2, 2, (36.4, -43.0, -24.6), 5.0),
                 ("_C1层大飞机L", HEAVY, 1, 4, (-21.1, -46.0, 50.0), 4.7), ("_C1层大飞机R", HEAVY, 1, 4, (36.4, -43.0, -24.6), 5.0),
                 ("_C2层狙击怪R", SNIPER, 1, 4)],
     "count": [("翁布里克斯的侍者L",), ("翁布里克斯的侍者R",), ("翁布里克斯的侍者L", "翁布里克斯的侍者R"), ()],
     "events": [(None, "make", "SceneEffect", "魔眼出生效果BUL"), (None, "make", "SceneEffect", "魔眼出生效果BUR"),
                (("翁布里克斯的侍者L", "翁布里克斯的侍者R"), "orb", "Strike2交互球LL", "传输终端左", "以太链接LL")]},
    {"text": "TID_ETS_JSS2.Strike2_L3_NOD.jUw9tybvfyHY6rqXPrWFVc", "orbs": 2,
     "title": "TID_ETS_JSS2.Strike2_L3_NOD.jUw9tybvfyHY6rqXPrWFVc.Data.nodeTitle",
     "enemies": [("_C回头飞机R", SHANK, 2, 6, (40.1, -52.1, -26.0), 5.1)],
     "events": [(None, "orb", "Strike2交互球RR", "传输终端右", "以太链接RR")]},
    # both terminals have an orb: the boss flees down the shaft, and the player follows
    {"text": "TID_ETS_JSS2.Strike2_L3_NOD.eoLvRDgbVSc6nKZfYwTfaZ", "music": "play_strike2_section_08", "back": "阶段复活点_09塞完球",
     "title": "TID_ETS_JSS2.Strike2_L3_NOD.eoLvRDgbVSc6nKZfYwTfaZ.Data.nodeTitle", "seconds": 7,
     # the middle floor, which can break, and air that slows down who falls
     "events": [(None, "make", "BrokenFloor", "破碎地板1"),
                (None, "hide", *(f"jia_building_circledevice003_c1_00{i}" for i in (4, 5, 6))),
                (None, "make", "BufferZoneEntity", "垂直缓冲区域3", slows(25.0, -15.0, -90.0)),
                (None, "make", "BufferZoneEntity", "垂直缓冲区域4", slows(16.0, -16.0, -100.0)),
                (1.2, "flee"), (2, "make", "SceneModelEffect", "上升气流"), (2.2, "open_lid", "动画播放器1"),
                (2.2, "make", "SceneModelEffect", "地板喷气特效")]},
    {"text": "TID_ETS_JSS2.Strike2_L3_NOD.Ss2a8CvvMFq4ALPQGgaFLQ", "go": "Radar_L4start",
     "title": "TID_ETS_JSS2.Strike2_L3_NOD.Ss2a8CvvMFq4ALPQGgaFLQ.Data.nodeTitle",
     "events": [(3, "make", "SpiningBlock", "旋转掩体", {"charid": "s4119", "platformIdx": 2, "Status_state": 2})]},
    {"text": "TID_ETS_JSS2.Strike2_L4_NOD.z9nFDGHt8NfRmhbxPPYXAV", "title": "TID_ReusableTerms_ob", "music": "play_strike2_section_09",
     "back": "阶段复活点_10boss中层", "boss": True,
     "enemies": [("_B5中层自爆2", SHANK, 1, 5, 7.2), ("_B5中层自爆3", SHANK, 1, 5, 7.5), ("_B5中层自爆2第二波", SHANK, 1, 13, 7.7),
                 ("_B5中层自爆3第二波", SHANK, 1, 13, 8.3), ("_B5中层自爆1第二波", SHANK, 1, 14, 8.1)]},
]}}


class Level:
    """A level script: what stands in a place, by name."""
    def __init__(self, script):
        self.script = script
        with open(os.path.join(enemies.LEVELS, script + ".json"), encoding="utf-8") as f:
            self.things = json.load(f)["Entities"]
        self.keys = {thing["Edit"].get("editName"): key for key, thing in self.things.items()}

    def __getitem__(self, name):
        return self.things[self.keys[name]]

    def position(self, name):
        return self.place(self[name])

    def rotation(self, name):
        return self.turn(self[name])

    def place(self, thing):
        return thing["Property"].get("position") or thing["Edit"]["localPosition"]

    def turn(self, thing):
        """Degrees around x, y and z. Directions are relative to the parent."""
        x, y, z = thing["Edit"].get("localDirection") or (0.0, 0.0, 0.0)
        parent = self.things.get(thing["Edit"].get("parent"))
        while parent:
            y += (parent["Edit"].get("localDirection") or (0.0, 0.0, 0.0))[1]
            parent = self.things.get(parent["Edit"].get("parent"))
        return x, y, z

    def start(self, name):
        """Where the enemies of a group come from: a door or a hole behind which they appear."""
        place = self[name]["Property"]
        yaw, pitch = (math.radians(place.get("capsuleModelBornAngle" + turn, 0.0)) for turn in ("Yaw", "Pitch"))
        away = place.get("capsuleModelBornDistance", 0.0)
        return [p + away * d for p, d in zip(self.position(name), (
            math.sin(yaw) * math.cos(pitch), math.sin(pitch), math.cos(yaw) * math.cos(pitch)))]


    def ids(self, name):
        """The properties of an entity by which the client knows what it is here: one thing, or one of a group of enemies."""
        key = self.keys[name]
        alone = self[name]["Type"] not in ("BatchSpawn", "MonsterBubbleBox")
        return {"belongEtsName": self.script, **({"instanceID": key, "entityKey": key} if alone else {"belongSpawnKey": key})}


@functools.lru_cache(maxsize=None)
def level(script):
    return Level(script)


def usable(number, sound, condition, **result):
    """The properties of a thing that the player can use. number: what the button says (InteractData); sound: an audio event;
    condition: (kind, number) that the client checks before it shows the button."""
    conditions = [{"interactCondType": condition[0], "conditionID": condition[1], "failTips": "", "stageConditionID": -1}] if condition else []
    return {"Interact_num": 1, "Interact_cfgs": [{
        "interactID": number, "interactAudio": sound, "num": -1, "interactCount": 0, "isLongPress": 0, "destroyOnExhaust": 0,
        "interactGraphEvent": "", "interactEffectID": "", "interactEffectScale": 1.0, "interactEffectIDDelay": 0.0,
        "interactScreenEffectID": "", "interactScreenEffectIDDelay": 0.0, "failConditionShowType": 0, "redDotName": 0, "statusData": [],
        "interactCondList": conditions,
        "interactResult": {"haveInteractResult": 1, "pickUpLiteTransformID": 0, "transformsLiteExit": [], "pickUpSkillID": "",
                           "jumpToPanelID": "", "teleportSpaceNo": 0, "teleportYaw": 0.0, "teleportPos": [], "firstClickEvent": "",
                           "addBuffIDList": [], "addBuffTime": -1.0, "dialogPlay": "", **result}}]}


ORB = {"sunshinePrefabID": "Strike2Ball", "scale": 2.0, **usable(84, 200045, (8, "104006"), pickUpLiteTransformID=int(CARRY))}
TERMINAL = {"sunshinePrefabID": "Strike2Transmission", **usable(67, 200047, (4, ""), transformsLiteExit=[int(CARRY)])}


def skills(session, form, has):
    """What the buttons do while the player carries an orb. Afterwards they do what they did before: a rocket launcher has the fire button, too."""
    ids = [form["skillID"], *form["ReplaceSkills"]]
    for prop, entries in prologue.skills(ids).items():
        if prop in ("SkillLite_skillData", "Slot_slotData"):
            for key, value in entries.items():
                if value.get("skillID") in ids:
                    session.abilities.set(prop, key, value=value if has else session.abilities.known.get(prop, {}).get(key))


def arm(session, number, orb, data, loaded=False):
    """The player carries an orb (an entity) from now on: another form (SkillLiteTransformData) with a weapon of its own. Returns the slot
    of the weapon that he had in his hands, or nothing if the table is not there. loaded: it is a real weapon, with bullets."""
    player, form = session.avatar_id, combat.table("SkillLiteTransformData").get("Data", {}).get(number)
    if form is None:
        return None
    # The inventory can arrive before OnSetWeapon. An empty return slot would look like a failed pickup.
    own = session.slot if session.ammo else gate.NO_WEAPON
    if not own:
        own = "kinetic" if "kinetic" in session.ammo else next(iter(session.ammo))
    uid = f"{form['tmpUseWeapon']}_{next(session.combat.numbers)}"
    session.set_props(orb, {"Interact_carryOwnerID": player.decode()})
    session.set_attr(player, ["Backpack_weaponData", uid], {"weaponID": form["tmpUseWeapon"], "ammoNum": 0}, gate.PROP_AMAP)
    session.set_attr(player, ["Equip_showWeaponItems", HAND], {"weaponID": form["tmpUseWeapon"], "dyeColor": 0}, gate.PROP_AMAP)
    session.set_attr(player, ["Equip_weaponUid", HAND], uid)
    if loaded:
        session.ammo[HAND] = [uid, form["tmpUseWeapon"], *prologue.magazine(form["tmpUseWeapon"])]
        session.show_ammo(HAND)
        session.slot = HAND
    skills(session, form, True)
    session.set_props(player, {"InteractAvatar_carryEntityID": orb.decode(), "SuperAbility_transformID": form["TransformID"],
                               "SuperAbility_tmpInstanceData": {**data, "entityID": orb.decode()}})
    session.entity_call("Weapon.ServerSetWeapon", HAND, True, eid=player)
    session.set_props(player, {"Weapon_usingSlot": HAND})
    return own


def disarm(session, number, own):
    """He has his weapon (its slot) in his hands again."""
    player, form = session.avatar_id, combat.table("SkillLiteTransformData")["Data"][number]
    if session.ammo.pop(HAND, None):
        session.slot = own
    skills(session, form, False)
    session.entity_call("Weapon.ServerSetWeapon", own, True, eid=player)
    session.set_props(player, {"Weapon_usingSlot": own, "SuperAbility_transformID": 0})
    session.entity_call("SuperAbility.ExitTransformServer", form["TransformID"], {"slot": 10}, eid=player)
    session.set_props(player, {"InteractAvatar_carryEntityID": "", "SuperAbility_tmpInstanceData": {
        "belongEtsName": "", "entityType": "", "entityKey": "", "entityID": ""}})


# Activities with a course of their own: what the session calls them
GAMES = {"prey": prey, "legacy": legacy, "bulwark": bulwark, "leviathan": leviathan, "trove": trove, "ironbar": ironbar}


def rules(gameplay):
    """An activity: its dungeons or, for a playlist, its activities; who may play it, and how hard it is."""
    return combat.table("ActivityRuleData").get(str(gameplay), {})


def game(gameplay):
    """Its name in GAMES, if an activity has a course of its own."""
    return next((name for name, kind in GAMES.items() if kind.dungeon(gameplay)), None)


def event_maps(gameplay):
    """Local combat practice only. No event match, score or prize."""
    rule = rules(gameplay)
    if rule.get("gameplayType") in missions.EVENTS:
        for place in missions.maps(rule):
            if rule["gameplayType"] == missions.STRIKE_VARIANT:
                if combat.table("DungeonData").get(str(place), {}).get("dataEntity") != "DungeonStrikeDataEntity":
                    continue
            if (place in missions.dungeons(missions.EVENTS) and missions.begin(place)
                    and any(step.get("enemies") for step in missions.plan(place))):
                yield place


def solo_mission(gameplay):
    """A standalone quest mission, entered like the quest panel. Leave chains and onboarding to the quest."""
    rule = rules(gameplay)
    places = rule.get("dungeonList") or []
    if rule.get("gameplayType") not in missions.KINDS or len(places) != 1:
        return None
    dungeon = places[0]
    if dungeon == prologue.M1 or dungeon not in missions.dungeons(missions.KINDS):
        return None
    if (dungeon in prologue.MISSIONS or prologue.begin(dungeon)) and prologue.story_of(dungeon):
        return dungeon


def course(gameplay):
    """The dungeon of an activity, when we know what happens there: it is written down (COURSES), or missions.py works it out."""
    if kind := game(gameplay):
        return GAMES[kind].dungeon(gameplay)
    places = [cordon.dungeon(gameplay)] if rules(gameplay).get("gameplayType") == cordon.TYPE else rules(gameplay).get("dungeonList") or []
    if rules(gameplay).get("gameplayType") in missions.SOLO_ROUTES:
        return next((d for d in places if d in missions.dungeons(missions.SOLO_ROUTES)
                     and combat.table("DungeonData").get(str(d), {}).get("dataEntity")), None)
    return next((dungeon for dungeon in places if dungeon in COURSES or dungeon in missions.dungeons(missions.TEAMS)), None)


def legends():
    """The missions of the Legendary Campaign that are open: their pages. The client knows the hard forms of these (its page ends there)."""
    return sorted(rule["entranceID"] for gameplay, rule in combat.table("ActivityRuleData").items() if on_page(gameplay) and course(gameplay))


SEEN = 2941  # the week of 2026-05-18, when Surrounded was open


def of_the_week(week=None):
    """The four missions of the Legendary Campaign of that week, the others are closed then. A player of the live game knows two of the four weeks:
    Surrounded, Revelations, Forgotten Bounty and Trespassers, then Mine Rescue, Labyrinth, Desperado and Armageddon. Each mission has two
    pages, with other shields and Shinkas, and comes with the other one the next time: 1503 is Surrounded, with 15031 and 15032. SEEN is a week
    with the first four (docs/strikes.md). Which of the two pages they had then is ours."""
    half, form = divmod(((bounties.week() if week is None else week) - SEEN) % 4, 2)[::-1]
    return [mission * 10 + form + 1 for mission in (range(1503, 1507), range(1507, 1511))[half]]


def rotation(day):
    """What some activities stand for today, among them the raids: {activity: activity}. In which order they come is ours."""
    found = {int(gameplay): [one for one in rule["gamePlayListRotate"] if course(one)]
             for gameplay, rule in combat.table("ActivityRuleData").items() if rule.get("gamePlayListRotate")}
    return {gameplay: ones[day % len(ones)] for gameplay, ones in found.items() if ones}


def on_page(gameplay):
    """Whether it is one of the missions on the page of the Legendary Campaign. Others are forms of them for events."""
    rule = rules(gameplay)
    return rule.get("gameplayType") == LEGENDARY and gameplay.endswith("01") and rule["entranceID"] <= LAST_LEGEND


def challenges(gameplay=None):
    """The times to beat in the Legendary Campaign, or in one mission of it: {task: (seconds, reward)}."""
    found = {}
    for task, rule in combat.table("TargetListenData").items():
        condition = rule.get("condition", {})
        if rule.get("listenEvent") == "GamePlaySucceed" and condition.get("totalTime") in FAST and isinstance(condition.get("gamePlayId"), list):
            if any(on_page(str(one)) and gameplay in (None, one) for one in condition["gamePlayId"]):
                found[int(task)] = condition["totalTime"], FAST[condition["totalTime"]]
    return found


def place(gameplay):
    """The map of a strike that we have. A harder form can be another dungeon there."""
    return combat.table("DungeonData").get(str(course(gameplay)), {}).get("spaceno")


def team(me, avatar, role):
    """The fireteam of a player (me: his entity id) who is on his own. The client only takes it when he is created."""
    return {"Team_teamID": "0_" + me, **fireteams.settings(avatar), "Team_teamRecruitmentHistory": dict(avatar.get("listings", {})), "Team_teamData": {
        "leaderID": me, "teamSize": fireteams.SIZE, "teamRecruitment": {}, "leaderRequestDict": {}, "teamJoinList": [], "teamMemberDict": {me: {
            "id": me, "uid": int(avatar["roleid"]), "aid": str(avatar["roleid"]), "name": avatar.get("name", ""), "teamNo": 1, "joinTime": time.time(),
            "teamLevel": avatar.get("teamLevel", 1), "chapterLevel": 1, "roleID": role, "gameplayID": 0, "activityState": IDLE,
            "spaceno": HAVEN, "position": list(gate.SPAWN)}}}}


# The Legendary Campaign: the type of its activities (chapters 11 to 13 are in the tables, but not on the page), and what it gives. Until there
# are twelve of them in a week, more Infusion Cores are in the chest of a mission than later: the page counts them, for all its difficulties
# together. Under seven minutes and under ten minutes there is something else, once for the four missions that share it (TargetListenData)
LEGENDARY, LAST_LEGEND = 27, 15102
CORE, CORES_A_WEEK = 4500004, 12  # the item; ConstData.LEGEND_WEEKLY_LIMIT_NUM
CROTAS_END = range(200601, 200609)  # the raid whose data entity has the clash with Crota (docs/crota.md)
DOWN = 10.0  # seconds that somebody who comes back waits while all of the others are down. Ours
WHEEL = 10.0  # seconds that Shifting Gates waits for a client whose loading screen does not say that it has shown the event. Ours
REVIVES = 2  # so often one comes back there (DungeonNumericalData 35, wipeOutLimit). After that the mission is lost
FAST = {421: "Legend_Gold_first", 601: "Legend_Silver_first"}  # seconds: the reward (LegendMissonTaskData)
UNDONE, REWARDED = 0, -2  # UConst.LMTaskState; without a state the client takes it as done

CHEST = {"BornStatus_bornState": 2, "gameplayRewardType": "Normal", "GuideUI_visible": 1, "GuideUI_enableAvatar": 1, "GuideUI_style": -1,
         "GuideUI_offset": [0, 1.0, 0], "GuideUI_template": "PublicEventTreasure", "Status_state": CLOSED, **usable(61, 0, None)}


class Boss:
    """Umbliks-7, the big Servitor of the strike 300301. He does one thing after another (fight); the numbers of his skills are
    those of MonsterSkillData, and when he does what follows the recording."""
    SKILLS = "MS_Primeservitor_Default_"
    SLAM, BEAM, SWEEP, TELEPORT, LAST_BEAM, VOLLEY, STUNNED, DASH = "00", "01", "03", "04", "06", "07", "08", "09"
    # where he goes: a point on the ground, and how high he floats above it
    CENTRE, SMASH = ((0.5, -337.0, 0.2), 1.3), ((0.5, -334.6, -0.5), 3.4)
    MIDDLE = ((-7.2, -337.3, -4.1), 1.8), ((8.3, -337.3, -3.8), 1.8)
    LOWER = ((4.2, -468.5, -9.1), 4.0), ((12.1, -462.0, -3.2), 0.0)
    LAST, DOWN = ((3.7, -468.4, -6.6), 5.1), ((3.7, -472.4, -6.6), 3.5)
    SMASHED, RINGS = 0.7, 0.3  # with so much of his health he breaks the floor, and calls his Servitors

    def __init__(self, strikes, name, prefab_id):
        self.strikes, self.session = strikes, strikes.session
        strikes.come(name, prefab_id, 1)
        self.enemy = self.session.enemies.alive([name])[0]
        self.enemy.led = True
        strikes.protect(self.enemy, True)
        self.plan, self.until = None, 0.0  # what he is doing, and until when

    @property
    def health(self):
        return self.session.monsters.get(self.enemy.eid, 0.0) / self.session.full.get(self.enemy.eid, 1.0)

    def does(self, skill, to=None, up=0.0):
        """He uses a skill, which can take him somewhere; gives the seconds that it takes."""
        self.session.combat.strike(self.enemy, self.SKILLS + skill, time.monotonic(), to, up)
        return self.enemy.blows[self.SKILLS + skill].seconds

    def go(self, place):
        protected = self.enemy.immune
        self.strikes.protect(self.enemy, True)
        yield self.does(self.TELEPORT, *place)
        self.strikes.protect(self.enemy, protected)

    def flee(self):
        yield self.does(self.DASH, (19.4, -99.3, 12.4))
        yield from self.go(self.CENTRE)

    def fight(self):
        yield 2.0
        self.strikes.protect(self.enemy, False)
        yield 1.0
        places = itertools.cycle(self.MIDDLE)
        while self.health > self.SMASHED:
            yield from self.go(next(places))
            yield self.does(self.BEAM)
        self.strikes.protect(self.enemy, True)
        yield from self.go(self.SMASH)
        self.strikes.smash()
        yield self.does(self.SLAM) + 3.0
        self.strikes.protect(self.enemy, False)
        places = itertools.cycle(self.LOWER)
        while self.health > self.RINGS:
            yield from self.go(next(places))
            for skill in random.choice(((self.VOLLEY,), (self.SWEEP,), (self.SWEEP, self.SWEEP))):
                yield self.does(skill) + random.uniform(1, 3)
        self.strikes.protect(self.enemy, True)
        yield from self.go(self.LAST)
        guards = self.strikes.guards()
        while not self.strikes.dead(guards):
            yield 0.5
        self.strikes.protect(self.enemy, False)
        yield self.does(self.STUNNED, *self.DOWN) + 1.5
        self.strikes.last_wave()
        while True:
            yield self.does(random.choice((self.LAST_BEAM, self.SWEEP, self.VOLLEY))) + 1.0

    def tick(self, now):
        if self.plan and self.health > 0 and now >= self.until:
            self.until = now + next(self.plan, math.inf)


def objective(session, node, title, description, count, number, counts=True, *, seconds=0.0, kind=7):
    """Show an objective, optionally with a counter, on the left of the screen. kind: TaskTypeEnum, 7 is a strike."""
    session.set_attr(session.avatar_id, ["Task_taskUIControlNodes", node], {
        "nodeID": node, "result": 0, "finishList": [0], "bbValueList": [count], "hideList": [1], "showLoopTask": 0,
        "startDataJs": {
            "taskID": "defaultETSTask", "taskType": kind, "st": time.time(), "nodeTitle": title, "etsName": "",
            "timeLimit": seconds, "showTimeLimit": 1, "groupType": 0, "groupNum": 1, "taskUIStyleID": -1, "titleRightContent": "",
            "titleRightIcon": "guide_triangletile", "showTitleRightNode": 0,
            "bbList": [{
                "nodeDesc": description, "value": number, "itemStatusType": 0,
                "itemCompleteStatusType": -1, "isOptionalTask": 0, "optionalTimeLimit": -1, "isLoopTask": 0,
                "style1_type": 3 if counts else 0, "style1_visible": 1, "style1_textureKey": "" if counts else "icon_gambit_light",
                "style2_type": 0, "style2_graduation": -1,
                "style3_type": 0, "style3_promptText": "", "beginTextureKey": "", "newNodeDesc": "", "completeNodeDesc": ""}]}},
        gate.PROP_AMAP)


def progress(session, node, count, number):
    for field, value in (("bbValueList", float(count)), ("targetValueList", number), ("finishList", 0), ("hideList", 1)):
        session.set_attr(session.avatar_id, ["Task_taskUIControlNodes", node, field], [value])


class Strikes:
    """The strike that a session's player is in, if he is in one."""
    def __init__(self, session):
        self.session = session
        self.percent = None  # how far the loading screen of a match is
        self.fresh, self.waits = True, None  # he has just logged in (back); until when he waits because all of the others are down
        # Optional solo launch for activities omitted from the current menu (docs/activities.md).
        wanted, separator, selection = os.environ.get("DRGATE_ACTIVITY", "").partition("/")
        self.requested = int(wanted) if wanted.isdecimal() and len(wanted) <= 10 else None
        self.selection = int(selection) if selection.isdecimal() and len(selection) <= 10 else None
        if separator and not self.selection:
            self.requested = None
        self.pack_target = None
        self.gameplay = None  # what he plays or wants to play (ActivityRuleData)
        self.week = of_the_week()  # what his page of the Legendary Campaign shows if he has the limits
        self.today = {}  # which of several activities some entries of the menu stand for
        self.party = None  # those who look for a strike with him (matches.py)
        self.fireteam = fireteams.Fireteam(session)
        self.ironbar = ironbar.Bar(session)
        self.plan, self.until, self.ready = None, 0.0, False  # the way into it, and until when it waits; what he has said
        self.voting = True
        self.leave()

    def leave(self):
        if getattr(self, "level", None):
            self.session.back = None
            if self.node:
                self.session.set_attr(self.session.avatar_id, ["Task_taskUIControlNodes", self.node], None)
            self.session.mutated.leave()
        self.fixed_prey = False
        self.course, self.level = None, None
        self.ironbar.leave()
        self.step, self.since = -1, 0.0  # since: when this step began
        self.node, self.count, self.number = None, 0, 1  # the objective on the screen, its counter and what that goes up to
        self.events = []  # what is still to happen
        self.burnt = 0.0  # when the floor hurt him last
        self.things = {}  # name -> entity id
        self.kills, self.deaths, self.started = 0, 0, 0.0
        self.counts = collections.Counter()  # damage and healing (combat.DEALT, HEALED, TAKEN)
        self.orbs, self.filled = {}, 0  # orb -> the terminal it belongs in; how many are there
        self.slips = None, 0  # a step of the mission, and the revives that falls have cost there
        self.tutorial_team, self.mentor_reward = {}, None
        self.revives, self.over, self.done = 0, False, False  # how often he can still come back, in the Legendary Campaign; it is lost; it is won
        self.boss, self.data = None, None  # data: the entity with the state of the strike
        self.found, self.box = None, None  # what is in the chest, and its name in the level script
        self.better = False  # whether it is one of the better rewards of a week (highs.py)
        self.way = {}  # its row in GameplayRewardData
        self.film = None  # the one at the start, until it is over
        self.carried, self.own = None, ""  # the orb that the player carries, and the slot of the weapon he had in his hands
        self.lead = self  # whose strike it is: that of the host if there are several (crew.py). The others have only what is their own here

    def needs(self):
        """The enemies and the level scripts of all strikes, for DRGATE_LEVELS (enemies.py)."""
        armed = {group[1] for course in COURSES.values() for step in course["steps"] for group in step.get("enemies", [])}
        return [*{*armed, *itertools.chain(*(course["boss"] for course in COURSES.values()))}], [course["script"] for course in COURSES.values()]

    # ---- the Legendary Campaign ----
    def legend(self):
        """What the player has done there: the times that he has beaten, and the Infusion Cores of this week by page."""
        state, now = self.session.avatar.setdefault("legends", {"week": 0, "cores": {}, "tasks": []}), bounties.week()
        if state["week"] != now:
            state.update(week=now, cores={})
        return state

    def props(self):
        """For the login: what today's raids are, the missions of the Legendary Campaign that are open, all of them if the player does not
        have the limits (that is ours, locks.py), and what he has done there."""
        state = self.legend()
        self.today = rotation(rewards.today())
        return {"Gameplay_legendMissionList": self.pages(),
                "Gameplay_rotateGameplay": self.today,
                "Gameplay_LMTaskDict": {task: REWARDED if task in state["tasks"] else UNDONE for task in challenges()},
                "Gameplay_lmWeeklyItemLimit": {int(page): cores for page, cores in state["cores"].items()}}

    def pages(self):
        """The missions of the Legendary Campaign that he can play: what his page shows, until the next new_day."""
        self.week = of_the_week()
        return [page for page in legends() if page in self.week or not self.session.conditions.locks.on]

    def new_day(self):
        """It is 4:00 while he plays: on Mondays other missions of the Legendary Campaign are open."""
        if of_the_week() != self.week:
            self.session.set_props(self.session.avatar_id, {"Gameplay_legendMissionList": self.pages()})

    @property
    def legendary(self):
        return rules(self.gameplay).get("gameplayType") == LEGENDARY

    @property
    def game(self):
        """That of the session (GAMES), if this activity has a course of its own."""
        kind = game(self.gameplay)
        return self.ironbar if kind == "ironbar" else getattr(self.session, kind or "", None)

    @property
    def cordon(self):
        return rules(self.gameplay).get("gameplayType") == cordon.TYPE

    def cores(self):
        return self.legend()["cores"].get(str(rules(self.gameplay).get("entranceID")), 0)

    def count_cores(self, reward):
        """The page of the mission has less to give now, after this reward."""
        page = rules(self.gameplay)["entranceID"]
        found = sum(number for (item, _), number in rewards.roll(reward, self.session.rewards.rank).items() if item == CORE)
        if self.cores() < CORES_A_WEEK:
            self.legend()["cores"][str(page)] = min(CORES_A_WEEK, self.cores() + found)
            self.session.set_attr(self.session.avatar_id, ["Gameplay_lmWeeklyItemLimit", page], self.cores(), gate.PROP_INT)

    def legend_won(self, seconds):
        """What he gets for the time that he needed, and the cores of the chest are counted."""
        session, state = self.session, self.legend()
        session.set_props(self.data, {"gameEndTime": time.time()})
        self.count_cores(self.found)
        beaten = {task: reward for task, (limit, reward) in challenges(self.gameplay).items() if seconds < limit and task not in state["tasks"]}
        for task in beaten:
            state["tasks"].append(task)
            session.set_attr(session.avatar_id, ["Gameplay_LMTaskDict", task], REWARDED, gate.PROP_INT)
        session.rewards.give(*beaten.values())
        for index, limit in enumerate(sorted(FAST)):  # gold counts for silver as well
            if seconds < limit:
                session.season.happened("LMTargetAchived", index=index, gameplayID=self.gameplay,
                                        gamePlayDifficulty=rules(self.gameplay).get("difficulty"))

    # ---- the way into a strike and back ----
    def state(self, gameplay, state, **match):
        """What the player is doing, for the client. match: more about the search for a fireteam."""
        player = self.session.avatar_id
        self.session.set_props(player, {"Gameplay_gameplayID": gameplay, **{"Match_" + name: value for name, value in match.items()}})
        self.session.set_props(player, {"Gameplay_activityState": state})
        for name, value in (("gameplayID", gameplay), ("activityState", state)):
            self.session.set_attr(player, ["Team_teamData", "teamMemberDict", player.decode(), name], value)

    def match(self, gameplay, voting=True, again=False):
        """The player wants to play a strike, or any one of a playlist, or to race. 0: he does not want to any more. voting: with others who
        look for a fireteam too. In Operation Cordon they vote for the modifiers then. again: he goes on in a tower of the Realm of the Nine."""
        if gameplay and not self.fireteam.leads:  # the button of the client is the leader's, too
            self.session.log(f"strike {gameplay}: only the leader of the fireteam can start it")
            return
        self.voting = voting or game(gameplay) == "ironbar" or rivals.size(gameplay) > 1 and game(gameplay) == "trove"  # a match needs somebody to play against, whichever button it was
        self.stop_looking()
        if not again and (why := self.session.conditions.locks.why(self.today.get(gameplay, gameplay))):
            self.refuse(gameplay, why)
            return
        if rules(gameplay).get("gameplayType") == 28 and rules(gameplay).get("enableMatch"):
            import cardmatch
            import duels
            if (gameplay == duels.GAMEPLAY and cardmatch.available(self.session)
                    and cardmatch.deck(self.session.duels) and not self.fireteam.mates()):
                self.voting = True
                self.plan, self.until = self.search(gameplay, [gameplay]), 0.0
            else:
                self.state(0, IDLE, **SEARCH)
                self.session.entity_call("Gameplay.ServerStartGameplayFail", gameplay, NOT_OPEN, {}, eid=self.session.avatar_id)
            return
        if self.session.race.known(gameplay):
            self.plan, self.until = self.session.race.search(gameplay), 0.0
            return
        if self.session.nine.known(gameplay):
            self.plan, self.until = self.climb(gameplay, again), 0.0
            return
        gameplay = self.today.get(gameplay, gameplay)
        self.plan, found = None, [g for g in rules(gameplay).get("gamePlayList") or [gameplay] if self.known(g)]
        if found:
            asked = self.session.quests.asks_for(gameplay)
            reasons = {one: self.session.conditions.locks.why(one, asked) for one in found}
            found = [one for one in found if not reasons[one]]  # of a playlist only what he may play
            if not found:
                self.refuse(gameplay, next(iter(reasons.values())))
                return
            if host := self.running(found):
                self.state(0, IDLE, **SEARCH)
                host.bring(self.session)
                return
            mates = self.mates(gameplay, found)
            if mates is not None:
                self.plan, self.until = self.search(gameplay, found, mates), 0.0
        else:
            self.state(0, IDLE, **SEARCH)
            if gameplay:
                self.session.entity_call("Gameplay.ServerStartGameplayFail", gameplay, NOT_OPEN, {}, eid=self.session.avatar_id)

    def running(self, found):
        """One of those activities that runs already and lets him in: where one of his fireteam is, else, for somebody alone, a PvP match with bots.
        He does not wait then. (Ours: the client has nothing for coming back, and whether the live server filled places is not known.)"""
        me, mates = self.session, self.fireteam.mates()
        if not me.arrived or me.dungeon or me.offline:
            return None
        others = mates or [one for one in social.sessions.values() if one is not me and one.crew.bots.here and game(one.strikes.gameplay) == "ironbar"]
        hosts = [one.crew.lead.strikes for one in others if not one.offline]
        return next((host for host in hosts if host.gameplay in found and host.open()), None)

    def refuse(self, gameplay, why, who=None):
        """The player may not play it. The client says so (locks.py). who: the one of his fireteam who may not."""
        self.plan = None
        self.state(0, IDLE, **SEARCH)
        self.session.entity_call("Gameplay.ServerStartGameplayFail", gameplay, *(who or self.session).conditions.locks.refusal(gameplay, why),
                                 eid=self.session.avatar_id)

    def mates(self, gameplay, found):
        """Those of his fireteam who come along. What is not for so many goes out of found; if nothing is left, he plays alone (ours: a few activities
        are for one player here that were for more). Who has lost the connection stays behind. None: one of them cannot, and the client has said who."""
        mates = [one for one in self.fireteam.mates() if not fireteams.gone(one)]
        fits = [one for one in found if matches.size(one) > len(mates)]
        if not mates or not fits:
            return []
        for one in mates:
            asked = one.quests.asks_for(gameplay)
            reasons = {strike: one.conditions.locks.why(strike, asked) for strike in fits}
            fits = [strike for strike in fits if not reasons[strike]]
            busy = not one.arrived or one.dungeon and one not in self.fireteam.together()
            if busy or not fits:
                import locks  # it has this module
                self.refuse(gameplay, locks.NOT_MET if busy else next(iter(reasons.values())), one)
                return None
        found[:] = fits
        return [one.strikes for one in mates]

    def come_along(self, lead, gameplay, wanted, party):
        """The leader of his fireteam has begun to look, and he comes along."""
        self.party, self.voting = None, lead.voting
        if rules(gameplay).get("gameplayType") == cordon.TYPE or any(rules(one).get("gameplayType") == cordon.TYPE for one in wanted):
            mine, tower = self.session.cordon, lead.session.cordon.wish[0]
            mine.wish, mine.with_ = lead.session.cordon.wish, mine.state()["modifiers"][str(tower)]
        self.plan, self.until = self.search(gameplay, wanted, party=party), 0.0

    def known(self, gameplay):
        """Whether an activity can be played: we know the course of its dungeon, and have the level script."""
        dungeon = course(gameplay)
        try:
            if kind := game(gameplay):
                return kind != "ironbar" or not self.session.offline or ironbar.bots(gameplay) > 0  # offline there are only bots to play against
            if rules(gameplay).get("gameplayType") in missions.SOLO_ROUTES:
                return bool(dungeon and missions.names(dungeon) and level(missions.names(dungeon)[0])
                            and missions.begin(dungeon) and any(step.get("enemies") for step in missions.plan(dungeon)))
            return bool(dungeon and (level(COURSES[dungeon]["script"]) if dungeon in COURSES else missions.plan(dungeon)))
        except OSError:
            self.session.log(f"strike {dungeon}: its level script is missing in runtime/levels (tools/gamedata.py makes it)")

    def search(self, gameplay, wanted, mates=(), party=None):
        """What the live server did until the player was in the strike. It looked for others, and after 14 seconds it took bots. wanted: what he would
        play, any of them. Those who look for the same meet in a party (matches.py). mates: his fireteam, which comes along; for them, party is there already."""
        player, me = self.session.avatar_id, self.session.avatar_id.decode()
        self.ready = False
        self.party = party = party or matches.join(self, wanted, mates)
        for one in mates:
            one.come_along(self, gameplay, wanted, party)
        self.state(gameplay, MATCHING, confirmTime=time.time(), matchCount=len(party.members))
        yield 0.2
        while party.strike is None:
            if party.members[0] is self and (time.monotonic() > party.since + party.wait() or len(party.members) > 1 and not party.open):
                party.strike = random.choice(party.wanted)
                party.fill()
            else:
                yield 0.2
        strike = party.strike
        self.session.entity_call("Match.MatchSuccess", eid=player)
        self.state(strike, FOUND, confirmTime=0.0, matchCount=0)
        yield 1.0
        self.session.set_map(player, "Match_avatarState", {**{one.session.avatar_id.decode(): 0 for one in party.members}, **{name: 1 for name, *_ in party.bots}})
        self.session.set_map(player, "Match_confirmDict", {
            **{one.session.avatar_id.decode(): one.introduced(strike, one is self) for one in party.members}, **{name: bots.ready(name) for name, *_ in party.bots}})
        self.state(strike, CONFIRMING, confirmTime=time.time(), isMatchStart=int(self.voting))
        start = time.monotonic()
        while not self.ready and not party.gone and time.monotonic() < start + CONFIRM:
            yield 0.2
        if not self.ready and not party.gone:  # if he has said it himself, he is counted already: the client counts each time (2/1)
            self.ready = True
            party.said(self, 1)
        while not party.gone and not all(one.ready for one in party.members) and time.monotonic() < start + CONFIRM + 2:
            yield 0.2
        if party.gone:
            self.party = None
            yield 3.0  # the client shows who it was, and closes the window
            yield from self.search_again(gameplay, wanted, party)
            return
        yield 1.0
        if rules(strike).get("gameplayType") == 28:
            import cardmatch
            cardmatch.confirm(party)
            return
        if party.members[0] is self:
            yield from self.start(strike, [one.session for one in party.members[1:]])
            return
        self.state(strike, STARTING, confirmTime=-1.0)
        while not party.off and not party.gone:
            yield 0.2
        if party.gone:  # the first one is not there any more
            self.party = None
            yield from self.search_again(gameplay, wanted, party)
            return
        self.party = None
        self.state(strike, PLAYING, **SEARCH)

    def search_again(self, gameplay, wanted, party):
        """Somebody has said no. If he is of the fireteam, that counts for all of it; if not, the leader looks again, and the others with him."""
        if party.no and party.no.session in self.fireteam.mates():
            self.state(0, IDLE, **SEARCH)
        elif self.fireteam.leads:
            found = [*wanted]
            mates = self.mates(gameplay, found)
            if mates is not None:
                yield from self.search(gameplay, found, mates)

    def introduced(self, strike, own=True):
        """What the window with READY shows of the player. own: it is his."""
        avatar = self.session.avatar
        return {"uid": int(avatar["roleid"]), "name": avatar.get("name", ""), "teamLevel": avatar.get("teamLevel", 1), "camp": 2, "confirmState": 0,
                "chapterLevel": 1, "season_level": 1, "plaqueID": 0, "curTitle": 0, "curRankTitle": {}, "guildBrief": "", "psRank": 0, "troveRank": 0,
                **(self.session.cordon.wishes(own) if rules(strike).get("gameplayType") == cordon.TYPE else {})}

    def stop_looking(self, tell=False):
        """He does not look any more, and neither does the fireteam that looks with him. At the window with READY the others see who it was
        first (search). tell: his own client does not know yet."""
        if party := self.party:
            self.party = None
            party.leave(self)
            if tell:
                self.plan = None
                self.state(0, IDLE, **SEARCH)
            for one in self.fireteam.mates() if party.strike is None else ():
                if one.strikes.party is party:
                    one.strikes.stop_looking(True)

    def start(self, strike, others=None, *, fixed_prey=False):
        self.state(strike, STARTING, confirmTime=-1.0)
        yield 1.0
        party, self.party = self.party, None
        if self.voting and rules(strike).get("gameplayType") == cordon.TYPE:
            self.session.cordon.agree([one.cordon for one in others or ()])
        self.enter(strike, others if others is None else [one for one in others if not party or one.strikes in party.members])
        self.fixed_prey = fixed_prey
        if party:
            party.off = True
            self.session.crew.bots.wanted = len(party.bots)
        self.state(strike, PLAYING, **SEARCH)

    def climb(self, gameplay, again):
        """Into a tower of the Realm of the Nine (nine.py). There he is alone."""
        self.state(gameplay, STARTING, confirmTime=-1.0)
        yield 1.0
        self.gameplay = gameplay
        self.session.nine.begin(gameplay, again)
        self.state(gameplay, PLAYING, **SEARCH)

    def once_more(self, mates):
        """The leader starts it again, with those of his fireteam who are here, and with the strangers if he is the host."""
        if self.gameplay:
            crew = self.session.crew
            strangers = [one for one in crew.guests if one not in self.fireteam.mates()]
            self.plan, self.until = self.start(self.gameplay, [*mates, *strangers]), 0.0

    def again(self, match=False, door=False):
        """The player starts his strike once more, after its end or in the middle of it (door)."""
        if self.game is self.ironbar and not self.over:
            self.session.log("strike: nobody starts a match again while it is running")
        elif self.session.nine.known(self.gameplay):
            self.match(self.gameplay)
        elif self.gameplay and self.fireteam.together():
            leader = self.fireteam.team.leader
            if leader not in (self.session, *self.fireteam.together()):
                self.session.log("strike: the leader of the fireteam is not here, and only he can start it again")
            elif door:
                leader.strikes.fireteam.ask_leave(self.session)
            elif leader is self.session:  # on the result only the leader has the button, and his window takes no answer (PlayAgainSidePopUI)
                self.fireteam.ask_again(match)
        elif self.gameplay:
            race = self.session.race
            self.plan, self.until = (race.search if race.known(self.gameplay) else self.start)(self.gameplay), 0.0

    def enter(self, gameplay, others=None):
        """The player starts a strike. others: the sessions of those who come along. None: all who are in the mission with him already."""
        dungeon = ironbar.draw(gameplay) if game(gameplay) == "ironbar" else course(gameplay)
        self.session.combat.wake()
        place = None  # that of the mission (prologue.begin)
        if dungeon in COURSES:
            stage, start = level(COURSES[dungeon]["script"]), COURSES[dungeon]["start"]
            place = stage.position(start), math.radians(stage.rotation(start)[1])
        elif kind := game(gameplay):
            place = GAMES[kind].start(dungeon)
        self.gameplay = gameplay
        here = self.session.crew.again()
        guests = here if others is None else others
        self.session.crew.guests = [one for one in here if one not in guests]  # only who does not come along is sent home
        for one in (self.session, *guests):
            one.set_props(one.avatar_id, {"Dungeon_dgNo": dungeon})
        if game(gameplay) == "trove":
            return self.enter_gates(dungeon, place, [self.session, *guests])
        self.pack_target = self.session.hunt.target(gameplay)
        more = self.trip([self.session, *guests])
        previous_space = self.session.space_id
        self.session.enter_dungeon(dungeon, place, **more)
        if self.game is self.ironbar:
            self.session.mission = None  # on these maps that is the practice for one player
        if guests:
            self.session.crew.take(guests, self.session.position, self.session.yaw if place is None else place[1], {"dungeon": dungeon, **more})
        # RealmStrike reads the data entity while finishing the teleport, before arrive() (#363).
        if not guests and self.cordon and self.session.space_id != previous_space and self.session.dungeon == dungeon:
            self.create_run(time.time())

    def enter_gates(self, dungeon, place, sessions):
        """Into Shifting Gates: each has his own course of the match, in the same copy of the place (rivals.py). The teams stand beside each other
        at the beginning."""
        match, (spot, yaw) = rivals.Match(self.gameplay, sessions, rivals.bots(self.gameplay, len(sessions))), place
        match.squad.line_up(spot, yaw)
        for one in sessions:
            one.trove.coming = match
        for number, one in enumerate(sessions):
            one.strikes.gameplay = self.gameplay
            one.strikes.pack_target = None
            more = one.strikes.trip(sessions)
            if one is self.session:
                one.enter_dungeon(dungeon, place, **more)
            else:
                one.combat.wake()
                one.enter_space(self.session.spaceno, [*crew.beside(spot, yaw, number)], yaw, {"dungeon": dungeon, **more}, space_id=self.session.space_id)

    def back_to_gates(self, match):
        """Into Shifting Gates again after a lost connection. He begins at the bottom of the tower, as everybody did."""
        me, old = self.session, match.rejoin(self.session)
        me.log(f"strike: back into {old.dungeon}")
        spot, yaw = trove.start(old.dungeon)
        me.trove.coming, self.gameplay, self.pack_target = match, match.gameplay, None
        me.combat.wake()
        me.set_props(me.avatar_id, {"Dungeon_dgNo": old.dungeon})
        me.enter_space(old.spaceno, [*crew.beside(spot, yaw, 0)], yaw, {"dungeon": old.dungeon, **self.trip([*match.members(), me])}, space_id=old.space_id)
        me.crew.later(match.welcome, me, old)

    def trip(self, sessions):
        """What the client gets with the way into it. sessions: whom the loading screen shows."""
        gameplay, more = self.gameplay, {"exitSpaceNo": HAVEN}
        # Some clients have the level but no match loading card (ActivityUIHelper.GetComGamePlayData).
        self.percent = None
        if rules(gameplay).get("gameplayType") not in missions.SOLO_ROUTES:
            self.percent = 0
            more.update(gameplayID=gameplay, isMatchEnter=True, matchData={"gameplayID": gameplay, "avatarData": {
                **{one.avatar_id.decode(): one.strikes.card(gameplay) for one in sessions},
                **{bot.avatar_id.decode(): bot.loading() for bot in (self.session.trove.coming.squad.here if game(gameplay) == "trove" else ())}}})
        return more

    def open(self):
        """Whether somebody can still come into this one, which has begun (ActivityRuleData.joinAfterStart). Of those with a course of their own (GAMES)
        only the PvP matches and the hunts have it, and Operation Cordon has not. The Legendary Campaign is for one player."""
        crew = self.session.crew
        return bool(self.gameplay and self.data and self.session.arrived and self.session.position and not (
            self.over or self.done or self.game and not (self.game in (self.ironbar, self.session.prey) and self.game.open()) or self.cordon or self.legendary or crew.host or crew.empty) and
            rules(self.gameplay).get("joinAfterStart") and len(crew.members()) + len(crew.held()) < matches.size(self.gameplay))

    def keeps(self, who):
        """Whether this host's activity runs, and has a place for somebody who had lost the connection: whatever joinAfterStart says, he was in it.
        Shifting Gates has a course for each player: rivals.lost."""
        if self.game is self.ironbar:
            return self.ironbar.kept and crew.role(who) in self.ironbar.match.seats
        old, mine = self.session.crew.seats.get(crew.role(who)), self.session.crew
        taken = [one for one in {*mine.members(), *mine.held()} if one is not old]  # his own place may have been given away after some time
        return bool(old and len(taken) < matches.size(self.gameplay) and self.gameplay and self.data and self.session.dungeon and self.session.position
                    and not (self.over or self.done or self.game is self.session.trove)
                    and any(not fireteams.gone(one) for one in self.session.crew.members()))

    def back(self):
        """He has logged in again after he had lost the connection, or his game had crashed: what he was in still runs, and he goes into it. While all
        of the others are down he waits a moment, because they may begin again just then. Not for longer: he may be the one who can help them up."""
        me = self.session
        if not me.settled:
            return
        if not me.dungeon and (match := rivals.lost(me)):
            self.fresh = False
            return self.back_to_gates(match)
        host = next((one for one in getattr(me.proto, "sessions", {}).values() if one is not me and not one.crew.host and one.strikes.keeps(me)), None) if not me.dungeon else None
        if host and host.strikes.game is not host.strikes.ironbar and all(one.combat.dead for one in host.crew.members()):
            self.waits = self.waits or time.monotonic() + DOWN
            if time.monotonic() < self.waits:
                return
        self.fresh = False
        if host:
            me.log(f"strike: back into {host.dungeon}")
            host.strikes.bring(me)

    def bring(self, guest):
        """Somebody comes into the strike of this host after its beginning, or comes back."""
        dungeon, old = self.session.dungeon, self.session.crew.seats.get(crew.role(guest))
        old = None if old is guest else old
        guest.combat.wake()
        guest.set_props(guest.avatar_id, {"Dungeon_dgNo": dungeon})
        self.session.crew.late(guest, {"dungeon": dungeon, **self.trip([*self.session.crew.members(), guest])})
        guest.strikes.join(self)
        guest.back = self.session.back
        if old and self.game is not self.ironbar:  # he has logged in again. A match does this itself (Match.welcome)
            for name in "kills", "deaths", "counts":
                setattr(guest.strikes, name, getattr(old.strikes, name))
            self.session.set_attr(self.data, ["avatarInfo", old.avatar_id.decode()], None)
        self.session.set_attr(self.data, ["avatarInfo", guest.avatar_id.decode()], guest.strikes.player())
        self.session.set_props(self.data, {"playerAvatarCnt": len(self.session.crew.members())})
        guest.crew.later(guest.season.events.joined, self.gameplay)
        if hasattr(self.game, "welcome"):
            guest.crew.later(self.game.welcome, guest)
        elif self.cordon:
            guest.crew.later(self.session.cordon.welcome, guest)
        self.session.log(f"strike: {guest.avatar.get('name')} comes into it")

    def pass_on(self, heir):
        """The player leaves a PvP match that ran in his session, and it goes on in that of another one (Crew.pass_on)."""
        for name in "course", "level", "step", "since", "events", "things", "started", "data":
            setattr(heir, name, getattr(self, name))
        heir.lead, self.events, self.things, self.data = heir, [], {}, None
        self.ironbar.pass_on(heir.ironbar)

    def join(self, lead):
        """The player comes along into the strike of another one."""
        self.lead, self.gameplay, self.data, self.level, self.started = lead, lead.gameplay, lead.data, lead.level, lead.started

    @property
    def team(self):
        """The strikes of all who are in it, the host's first."""
        return [one.strikes for one in self.session.crew.members()]

    def players(self):
        """The strikes of all whom the client lists: in Shifting Gates those of the other teams, too."""
        match = self.session.trove.match if self.game is self.session.trove else None
        return [one.strikes for one in (*match.members(), *match.squad.here)] if match else self.lead.team

    @property
    def guests(self):
        """The strikes of those who are with this host. He is not always the first of the team: if his player is gone, he is not in it."""
        return [one.strikes for one in self.session.crew.guests]

    def card(self, gameplay):
        """What the loading screen shows of a player."""
        avatar = self.session.avatar
        return {
                "id": self.session.avatar_id.decode(), "uid": int(avatar["roleid"]), "name": avatar.get("name", ""), "roleID": self.session.characters.role, "camp": 2,
                "teamNo": 1, "team_level": avatar.get("teamLevel", 1), "chapter_level": 1, "plaqueID": 0, "curTitle": 0, "curRankTitle": {},
                "guildBrief": "", **(self.session.trove.loading() if game(gameplay) == "trove" else {})}

    def exit(self):
        """The player goes back to Haven."""
        if self.gameplay is None and not self.session.dungeon:
            return  # he is on his way: the client can ask twice, when the time is up while he presses the button
        self.ironbar.give_up()
        self.session.crew.lead.crew.seats.pop(crew.role(self.session), None)
        legendary = self.over_and_out()
        self.session.entity_call("Dungeon.LeaveDungeon", self.session.dungeon, eid=self.session.avatar_id)
        self.session.set_props(self.session.avatar_id, {"Dungeon_dgNo": 0})
        self.session.rewards.left()
        self.session.enter_space(HAVEN, gate.SPAWN, 0.0, out=legendary)

    def over_and_out(self):
        """He plays nothing any more, and is on his feet. Returns whether it was the Legendary Campaign."""
        legendary, told = self.legendary, self.over and game(self.gameplay) == "ironbar"
        self.gameplay = None
        if not told:  # at the end of a match the client was told; at a second time it shows the MVP once more (DungeonDataEntity._OnActivityStateChanged)
            self.state(0, IDLE)
        self.session.combat.wake()
        return legendary

    @property
    def scene(self):
        """CombatSceneData: how hard this strike is."""
        return rules(self.gameplay).get("combatSceneId") if self.level else None

    def reward(self):
        """What is in the chest (RewardDetail): something special at the first time, and something better a few times a week."""
        ways = combat.table("GameplayRewardData").get(str(self.gameplay), {}).get("Normal", {})
        self.way = ways.get("weekly", {})
        if self.legendary and "weekly" in ways and self.cores() < CORES_A_WEEK:
            return ways["weekly"]["rewardID"]
        way, self.better = self.session.highs.way(self.gameplay)
        self.way = way
        return way.get("rewardID", "Strike_Normal")

    def hand_out(self, box=None):
        more = [*self.game.extra()] if self.game is self.session.trove else []
        if self.mentor_reward:
            more.append(self.mentor_reward)
        for turn in range(self.session.rewards.multiplied(box, self.way)):  # each time a better one, as long as he has some left
            if turn:
                more.append(self.reward())
                if self.legendary:  # legend_won has counted the first one
                    self.count_cores(more[-1])
            if self.better:
                self.better = False
                self.session.highs.take(self.gameplay)
        self.session.rewards.won(self.gameplay, self.found, box, more)

    def create_run(self, now):
        """Send the state of the run. Its clock and the start movie still wait for arrival."""
        kind = ("DungeonLegendaryCampaignDataEntity" if self.legendary else self.game.entity if self.game is self.session.prey else medley.kind(self.session.dungeon) if self.game is self.ironbar else
                GAMES[game(self.gameplay)].ENTITY if self.game else
                "RaidHiveCrotaDataEntity" if self.session.dungeon in CROTAS_END else "DungeonStrikeDataEntity")
        if rules(self.gameplay).get("gameplayType") in missions.SOLO_ROUTES:
            kind = combat.table("DungeonData")[str(self.session.dungeon)]["dataEntity"]
        self.data = self.session.create_in_space(kind, {
            "createTime": now, "gameplayID": self.gameplay, "dungeonNo": self.session.dungeon, "gameTime": -1.0,
            "spaceid": self.session.space_id, "modelVisibleDict": {0: {}}, "avatarInfo": {one.session.avatar_id.decode(): one.player() for one in self.players()},
            **({"initReviveTime": REVIVES, "reviveTime": REVIVES} if self.legendary else {}),
            **(self.session.cordon.run() if self.cordon else {}), **(self.game.run() if self.game else {})}, self.session.position)

    def arrive(self):
        """The player stands in a new place."""
        for name, value in (("spaceno", self.session.spaceno), ("spaceid", self.session.space_id)):
            self.session.set_attr(self.session.avatar_id, ["Team_teamData", "teamMemberDict", self.session.avatar_id.decode(), name], value)
        if not self.gameplay or self.session.dungeon not in (ironbar.maps(self.gameplay) or [course(self.gameplay)]):
            return
        self.course, now = COURSES.get(self.session.dungeon), time.time()
        self.level = level(self.course["script"] if self.course else missions.names(self.session.dungeon)[0])
        import mentor
        rule = rules(self.gameplay)
        self.tutorial_team = mentor.tutorial(self.team, rule)
        self.revives, self.slips = REVIVES, (None, 0)
        if self.data not in self.session.in_space:
            self.create_run(now)
        self.session.set_props(self.data, {"startTime": now, "endTime": now + 1e6, "playerAvatarCnt": len(self.players()), "isDungeonStart": 1})
        if not self.started and self.gameplay not in bulwark.PRACTICE:
            for one in self.team:
                one.session.crew.later(one.session.season.events.joined, self.gameplay)
        self.started = now
        self.since = time.monotonic()
        for guest in self.guests:
            guest.join(self)
        film = combat.table("DungeonData").get(str(self.session.dungeon), {}).get("startMovieData", {})
        shown = rules(self.gameplay).get("difficulty") in film.get("difficulty", [])
        if shown:
            # The client plays it when the loading screen closes. It is named as a whole: a field would start it at once
            for one in self.team:
                one.session.crew.later(one.session.set_props, one.session.avatar_id, {"Movie_curMovie": {"movieType": 0, "movieID": film["id"]}})
        for one in (self, *self.guests):  # himself, too, if he is an empty host: Crew.carry_on ends it for him
            one.film = film["id"] if shown else None
        if self.game is self.session.trove:
            return self.loaded()
        self.later(FILM if shown else 1.5, "begin")
        self.session.entity_call("Match.MatchLoaded", eid=self.session.avatar_id)  # the loading screen closes

    def loaded(self):
        """Shifting Gates: when everything is there the loading screen draws the event of the match like a wheel, and says 100 five seconds later
        (MatchPVELoadingProxy._OnEventResourceLoadProgress). If it is closed before that, its timers go on without it and the client reports errors."""
        if self.percent is not None and self.percent < 100 and time.monotonic() < self.since + WHEEL:
            return self.later(0.2, "loaded")
        self.later(1.5, "begin")
        self.session.entity_call("Match.MatchLoaded", eid=self.session.avatar_id)

    def film_over(self, film):
        """The film at the start has ended, or the player has skipped it."""
        if film == self.film:
            self.film = None
            if self.lead is self:
                self.begin()

    def begin(self):
        """The strike begins. After OnTeleportOut the client shows the player only when he comes a second time."""
        self.events = [event for event in self.events if event[1] != "begin"]  # it waits for a film that never ends (FILM), and is not needed any more
        if not self.session.crew.ready() or any(one.film for one in self.guests) and time.monotonic() < self.since + FILM:
            return self.later(0.5, "begin")
        self.film = None
        self.session.mutated.begin()
        if self.legendary:  # the clock on the screen starts
            self.started = time.time()
            self.session.set_props(self.data, {"gameStartTime": self.started})
        if self.cordon:
            self.started = time.time()
            self.session.cordon.begin()
        if self.game:
            if self.game is not self.ironbar:  # there each team has its own place
                spot, yaw = GAMES[game(self.gameplay)].start(self.session.dungeon)
                match = self.session.trove.match if self.game is self.session.trove else None
                self.session.crew.go(crew.beside(spot, yaw, [*match.camps].index(self.session)) if match else spot, yaw)
            self.game.begin(self.data)
        elif self.course:
            start = self.course["start"]
            self.session.crew.go(self.level.position(start), math.radians(self.level.rotation(start)[1]))
            self.next()
        else:  # it runs as a mission does (prologue.Prologue), but for its end
            self.session.crew.go(*missions.begin(self.session.dungeon))

    def next(self):
        """On to the next step."""
        self.tell_done()
        self.step, self.since = self.step + 1, time.monotonic()
        if self.step == len(self.course["steps"]):
            self.won()
            return
        step = self.course["steps"][self.step]
        self.session.log(f"strike: step {self.step} {step['text']}")
        self.events = step.get("events", []) + [(when, "come", name, *group, *way) for name, *group, when, way in (
            (*wave[:4], wave[4:]) for wave in step.get("enemies", []))]
        self.tell(step)
        if "back" in step:
            self.comes_back(step["back"])
        if step.get("boss"):
            self.boss.plan, self.boss.until = self.boss.fight(), 0.0
        if "music" in step:
            self.play(self.course["music"], step["music"])

    def player(self, **more):
        """What the client shows of a player in the state of the strike and in its result."""
        avatar = self.session.avatar
        return {"uid": int(avatar["roleid"]), "name": avatar.get("name", ""), "roleID": self.session.characters.role,
                "camp": self.session.trove.camp if self.game is self.session.trove else 2, "guildId": "", "guildBriefName": "",
                "score": float(self.kills), "killNum": self.kills, "deadNum": self.deaths,
                "assistNum": 0, "plaqueID": 0, "talentNum": 1, "roleDressID": 0, "stickersData": {}, "skinColor": {},
                "reliquaryDressID": 0,
                # Without these the pages with the teams of Shifting Gates stay empty (TroveScorePopResProxy.setTeamInfo)
                **({"id": self.session.avatar_id.decode(), "inSpace": True, "level": avatar.get("teamLevel", 1)} if self.game is self.session.trove else {}), **more}

    def dealt(self, enemy, damage):
        """The player has hurt an enemy."""
        self.counts[combat.by_rank(combat.table("BasePrefab/MonsterPrefab").get(enemy.prefab_id, {}), combat.DEALT)] += damage

    def won(self):
        """The boss is dead: the others give up, the result is on the screen, and there is a chest."""
        if self.over or self.done:
            return
        self.session.mutated.won()
        session, team = self.session, self.team
        session.log("strike: won")
        seconds = time.time() - self.started
        if self.cordon and not self.session.cordon.won():
            self.lost()
            return
        self.done = True
        if self.pack_target:
            session.hunt.victory(self.pack_target)
            self.pack_target = None
        for enemy in session.enemies.alive():
            session.damage(enemy.eid, {}, session.monsters[enemy.eid])
        if self.course:
            self.play(self.course["music"], "play_strike2_section_12")
        session.set_props(self.data, {"isFinish": 1})
        solo_route = self.gameplay in bulwark.PRACTICE or rules(self.gameplay).get("gameplayType") in missions.SOLO_ROUTES
        taught = {}
        if self.tutorial_team:
            import mentor
            taught = mentor.tutorial([one for one in team if one in self.tutorial_team], rules(self.gameplay))
        for one in team:
            if one in taught:
                one.mentor_reward = one.session.mentor.taught(taught[one], rules(self.gameplay))
            if not solo_route:
                one.found = one.reward()
            if one.legendary:
                one.legend_won(seconds)
        # The solo courses have no event-specific settlement. Do not invent a strike chest.
        if not solo_route:
            self.treasure()
        for one in team:
            one.succeed(seconds)
        self.course, self.events = None, []

    def succeed(self, seconds):
        """What each of them has of it."""
        session, team = self.session, self.lead.team
        self.done = True
        session.entity_call("Dungeon.Succeed", self.result(seconds), eid=session.avatar_id)
        if self.gameplay in bulwark.PRACTICE:
            self.ended()
            return
        session.bounties.won(rules(self.gameplay))
        if self.found:
            session.handbook.receive(self.found)
        facts = session.cordon.facts if self.cordon else {"troveRanking": session.trove.place} if self.game is session.trove else {}
        session.season.won(self.gameplay, seconds, selfDeadNum=self.deaths, allDeadNum=sum(one.deaths for one in team), mvp=int(self.best() is self), **facts)
        session.quests.won_strike(self.gameplay)
        self.ended()

    def best(self):
        """The strikes of the player who has done most in it. That kills decide, and then the damage, is ours."""
        return max((one for one in self.players() if self.game is not self.session.trove or one.session.trove.camp == self.session.trove.camp), key=lambda one: (one.kills, sum(one.counts[kind] for kind in {*combat.DEALT})))

    def lost(self):
        """He has died once too often in the Legendary Campaign, or his score in Operation Cordon is too low. The result has the way out,
        and CHALLENGE AGAIN."""
        session = self.session
        session.log("strike: lost")
        session.set_props(self.data, {**({"gameEndTime": time.time()} if self.legendary else {}), "isFinish": 1})
        for one in self.team:
            one.session.entity_call("Dungeon.Failed", one.result(time.time() - self.started, False), eid=one.session.avatar_id)
            one.ended()
            one.over = True

    def ended(self):
        """So that he can play it again from there. The client still looks up the stage of Operation Cordon by its activity."""
        self.state(self.gameplay if self.cordon else 0, IDLE)

    def result(self, seconds, won=True):
        """What the screen after a strike shows: the numbers of the player, and the best that he has ever had here."""
        session, avatar, gameplay = self.session, self.session.avatar, str(self.gameplay)
        practice = self.gameplay in bulwark.PRACTICE
        if practice:
            avatar = {}  # show this run's numbers without changing the player's records
        done, best = avatar.setdefault("finished", {}), avatar.setdefault("records", {}).setdefault(gameplay, {})
        if won and not practice:
            done[gameplay] = done.get(gameplay, 0) + 1
            session.set_attr(session.avatar_id, ["Gameplay_finishGameplays", self.gameplay], done[gameplay], gate.PROP_INT)
        counts = {kind: float(n) for kind, n in self.counts.items()}
        sums = {kind: sum(n for part, n in counts.items() if part // 1000 == kind) for kind in (1, 2, 3)}  # damage, healing, damage taken
        best.update({str(kind): max(n, best.get(str(kind), 0.0)) for kind, n in sums.items()})
        if won and seconds < best.get("totalTime", math.inf):
            best["totalTime"] = seconds
            # Keep the character out of recordResultData, which holds only numbers.
            avatar.setdefault("recordRoles", {})[gameplay] = session.characters.role
            if len(self.lead.team) > 1:
                avatar.setdefault("recordTeams", {})[gameplay] = {
                    str(one.session.avatar["roleid"]): one.session.characters.role for one in self.lead.team}
            else:
                avatar.get("recordTeams", {}).pop(gameplay, None)
        if not practice:
            gate.DB.save()
        wait = 5.0 if self.game and not self.game.box else LEAVE - 120.0  # until the page with the result comes by itself: time for the chest
        return {"isSucceed": won, "mvp": self.best().session.avatar_id.decode(), "gameplayID": self.gameplay, "logicEndTime": time.time(),
                "totalTime": seconds, "leaveTime": LEAVE, "delayResultUI": wait, "hightRewrad": self.better, "taskFlag": False,
                "recordResultData": {int(kind) if kind.isdigit() else kind: n for kind, n in best.items()},
                "avatarInfo": {one.session.avatar_id.decode(): one.numbers() for one in self.players()},
                **(self.game.more() if self.game is session.trove else {})}

    def numbers(self):
        """The part of the result about this player."""
        session = self.session
        counts = {kind: float(n) for kind, n in self.counts.items()}
        sums = {kind: sum(n for part, n in counts.items() if part // 1000 == kind) for kind in (1, 2, 3)}
        equips = session.characters.equips[session.characters.role].values()
        return {**counts, **({"trovePlayerKill": session.trove.beaten} if self.game is session.trove else {}), **self.player(isRobot=False, weapons={uid: session.weapons[uid] for uid in equips if uid in session.weapons}, bondData={},
                             roleSettleEmoteSlots=session.wardrobe.result_emotes(session.characters.role),
                             curRankTitle={}, showDynamic=0, haloEffectLevel=0, signFlag=0, rolePrimeLevel=0,
                             roleAwokeFlag=0, entryTypeDict=sums)}

    def treasure(self):
        """The chest is where the level script has one, or beside the player if that is somewhere else. Without one he gets what would be
        in it at once. There is one for all: everybody opens it for himself."""
        session = self.session
        boxes = [name for name in self.level.keys if self.level[name]["Type"] == missions.CHEST and (not self.game or name == self.game.box)]
        self.box = min(boxes, key=lambda name: math.dist(self.level.position(name), session.position), default=None)
        if self.box is None:
            for one in self.team:
                one.hand_out()
            return
        spot = self.level.position(self.box)
        first = min((one.session for one in self.team if one.session.position), key=lambda one: math.dist(spot, one.position), default=session)
        x, y, z = first.position
        beside = None if math.dist(spot, first.position) < FAR else (x + 3 * math.sin(first.yaw), y, z + 3 * math.cos(first.yaw))
        self.create(missions.CHEST, self.box, beside, **CHEST, GuideUI_avatars=[one.session.avatar_id.decode() for one in self.team])
        for one in self.team:
            if one is not self and one.session.position and math.dist(beside or spot, one.session.position) > AWAY:
                one.hand_out()  # his client does not even show a chest that is so far away
                continue
            one.box, one.things[self.box] = self.box, self.things[self.box]
            one.session.set_attr(one.session.avatar_id, ["Dungeon_canPickReward", self.chest], [self.things[self.box].decode()])

    @property
    def chest(self):
        return f"{self.level.script}_{self.level.keys[self.box]}"

    def play(self, bank, event):
        self.session.entity_call("Audio.PlayAudioByBank", bank, event, [], False, self.session.spaceno, eid=self.session.avatar_id)

    # ---- the objective ----
    def tell(self, step):
        """What to do now, on the left of the screen. The client looks up the text."""
        self.node, counts = step["text"].rsplit(".", 1)[1], "orbs" in step or "count" in step
        self.count, self.number = self.counted(step), step.get("orbs") or len(step.get("count", "."))
        objective(self.session, self.node, f"ZH_STR(, {step['title']})", f"ZH_STR(, {step['text']}.Data.bbList.0.nodeDesc)",
                  self.count, self.number, counts)

    def counted(self, step):
        return self.filled if "orbs" in step else sum(self.dead(names) for names in step.get("count", ()))

    def tell_more(self, step):
        """The counter of the objective."""
        if (count := self.counted(step)) != self.count:
            self.count = count
            progress(self.session, self.node, count, self.number)

    def tell_done(self):
        if self.node:
            path = ["Task_taskUIControlNodes", self.node]
            for field, value in (("bbValueList", [float(self.number)]), ("finishList", [1]), ("result", 1)):
                self.session.set_attr(self.session.avatar_id, [*path, field], value)
            self.session.set_attr(self.session.avatar_id, path, None)
            self.node = None

    # ---- what stands there ----
    def create(self, cls, name, place=None, **props):
        """A thing of the level script. The client knows the rest of it. place: if it is not where the script has it."""
        self.things[name] = self.session.create_in_space(cls, {
            **self.level.ids(name), "rotation": list(self.level.rotation(name)), "scale": self.level[name]["Edit"].get("localScale", 1.0),
            **props}, place or self.level.position(name))

    def door(self, name, state):
        if state is None:
            self.session.remove_entity(self.things.pop(name))
        elif name in self.things:
            self.session.set_props(self.things[name], {"Status_state": state})
        else:
            self.create("EffectDoor", name, Status_state=state)

    def make(self, cls, name, props={}):
        self.create(cls, name, **props)

    def pads(self):
        """In the shaft: they throw a player who falls along the wall towards the middle."""
        for name, thing in ((name, self.level[name]) for name in self.level.keys if name and self.level[name]["Type"] == "LauncherPad"):
            self.create("LauncherPad", name, Status_state=2, charid=thing["Property"]["charid"], destPosition=thing["Property"]["destPosition"])

    def link(self, name):
        """A ray between two things. Which ones is in the level script."""
        self.create("LinkEffectMgrEntity", name, takeEffectID=-1)

    def hide(self, *models):
        """The client does not show these models of the scene any more. 0: the level (aoiLevels of the player) they are in."""
        for model in models:
            self.session.set_attr(self.data, ["modelVisibleDict", 0, model], {"modelName": model, "defaultVisible": 0}, gate.PROP_AMAP)
        self.session.entity_call("OnModelVisibleChange", eid=self.data)

    def turn(self, model, state):
        """A model of the scene that can move goes to another state."""
        self.session.set_attr(self.data, ["modelState", model], {"changeTime": time.time(), "modelName": model, "state": state, "entityId": ""},
                              gate.PROP_AMAP)
        self.session.entity_call("UpdateModelState", model, state, [], "", eid=self.data)

    # ---- the boss ----
    def boss_comes(self, name, prefab_id):
        self.boss = Boss(self, name, prefab_id)

    def flee(self):
        """The boss breaks loose, the glass in front of him is gone, and the light is another one."""
        self.gone("连线特效管理对象", "连线起始特效", "连线末端特效")
        self.session.set_props(self.things["场景对象管理器"], {"takeEffectID": -1})
        self.boss.plan, self.boss.until = self.boss.flee(), 0.0

    def open_lid(self, name):
        """The way down the shaft."""
        for field, value in (("beginTime", time.time()), ("action", "AnimationOpen")):
            self.session.set_props(self.things[name], {field: value})

    def later(self, seconds, what, *args):
        self.events.append((time.monotonic() - self.since + seconds, what, *args))

    def smash(self):
        """The boss breaks the middle floor. It shakes first."""
        self.play(self.course["music"], "play_strike2_section_10")
        self.later(2.2, "make", "SceneModelEffect", "地板开始震动特效")
        self.later(2.2, "status", 4, "破碎地板1", "旋转掩体")
        self.later(2.4, "make", "SceneModelEffect", "地板持续震动特效")
        self.later(4.0, "status", 3, "破碎地板1")
        self.later(6.0, "status", 3, "旋转掩体")
        self.later(8.8, "make", "SceneModelEffect", "地板碎裂特效")
        self.later(10.0, "gone", "破碎地板1", "旋转掩体", "地板开始震动特效", "地板持续震动特效")
        self.later(10.0, "comes_back", "阶段复活点_11boss下层")
        for name, prefab_id, edge, seconds in (
                ("_B5常规远程_1", SHANK, (-45.9, -455.8, 8.8), 10.3), ("_B5常规远程_4", SHANK, (-45.9, -455.8, 9.1), 10.3),
                ("_B5狙击飞机1", FLYER, (-4.1, -455.0, 8.1), 17.2), ("_B5狙击飞机2", FLYER, (8.9, -455.0, 12.5), 19.7),
                ("_B5狙击飞机3", FLYER, (-13.1, -455.0, -13.4), 16.8)):
            self.later(18.0, "come", name, prefab_id, 1, edge, seconds)

    def guards(self):
        """Six Servitors around the boss. The outer three protect the inner three, each its own one, and those protect him.
        Returns the inner ones."""
        self.play(self.course["music"], "play_strike2_section_11")
        for i in (1, 2, 3):
            inner, outer = f"内圈连线魔眼{i}", f"外圈连线魔眼{i}"
            for start, who in ((1.0, inner), (4.0, outer)):
                self.later(start, "make", "SceneEffect", f"{who[0]}魔眼出生效果下{i}")
                self.later(start + 3.0, "come", who, GUARD, 1)
            self.later(4.0, "guarded", inner)
            self.later(4.0, "link", f"内圈连线特效管理器 - 普通{i}")
            self.later(7.0, "link", f"外圈连线特效管理器 - 虚空{i}")
            self.events += [((outer,), "unguarded", i), ((inner,), "gone", f"内圈连线特效管理器 - 虚空{i}")]
        return tuple(f"内圈连线魔眼{i}" for i in (1, 2, 3))

    def guarded(self, name):
        for enemy in self.session.enemies.alive([name]):
            self.protect(enemy, True)

    def unguarded(self, i):
        """An outer Servitor is dead: the inner one is not protected any more, and its ray to the boss has another colour."""
        for enemy in self.session.enemies.alive([f"内圈连线魔眼{i}"]):
            self.protect(enemy, False)
        self.gone(f"外圈连线特效管理器 - 虚空{i}", f"内圈连线特效管理器 - 普通{i}")
        self.link(f"内圈连线特效管理器 - 虚空{i}")

    def last_wave(self):
        for i, edge, seconds in ((1, (-4.1, -466.8, 8.1), 8.1), (2, (18.3, -466.8, 2.4), 8.3), (3, (10.8, -466.8, -19.9), 8.5),
                                 (4, (-9.5, -466.8, -11.3), 8.0)):
            self.later(1.0, "come", f"_B5常规第二波远程_{i}", SHANK, 1, edge, seconds)

    def status(self, state, *names):
        """Those that are there: a quick team can be ahead of what is still to come."""
        for name in self.there(names):
            self.session.set_props(self.things[name], {"Status_state": state})

    def gone(self, *names):
        for name in self.there(names):
            self.session.remove_entity(self.things.pop(name))

    def there(self, names):
        lacks = [name for name in names if name not in self.things]
        if lacks:
            self.session.log(f"strike: not there (yet): {lacks}")
        return [name for name in names if name in self.things]

    def comes_back(self, name):
        """Where the player comes back from now on."""
        for one in self.session.crew.members():
            one.back = self.level.position(name), math.radians(self.level.rotation(name)[1])

    # ---- orbs ----
    def terminal(self, name, side):
        self.create("InteractSubmitorEntity", name, **TERMINAL)
        self.create("SceneEffect", side + "以太流动效果")

    def orb(self, name, terminal, glow):
        """An orb appears, and the terminal it belongs in opens. glow: around the orb."""
        self.orbs[name] = terminal, glow, terminal[-1] + "侧"  # the names of the effects at a terminal begin with its side
        self.create("InteractWeaponEntity", name, **ORB)
        for effect in (glow, self.orbs[name][2] + "塞球机以太效果"):
            self.create("SceneEffect", effect)
        self.session.set_props(self.things[terminal], {"Status_state": READY, "Interact_open": 1})

    def use(self, eid):
        """The player has used something. Says whether it was a thing of the strike."""
        lead = self.lead
        arsenal = self.session.others.pvp.arsenal
        if arsenal and arsenal.take(self.session, eid):
            return True
        if lead.game is lead.session.prey and lead.game.use(eid, self.session):
            return True
        name = next((name for name, thing in {**lead.things, **self.things}.items() if thing == eid), None)
        if name in lead.orbs and not self.carried:
            if not any(one.carried == name for one in lead.team):
                self.pick_up(name)
        elif self.carried and name == lead.orbs[self.carried][0]:
            self.hand_in()
        elif name and name == self.box and name in self.things:
            with self.session.crew.only():
                self.session.set_props(eid, {"Status_state": OPENED, "GuideUI_visible": 0})
            self.session.set_attr(self.session.avatar_id, ["Dungeon_canPickReward", self.chest], None)
            self.hand_out(eid)
            self.things.pop(name)
        return name is not None

    def pick_up(self, name):
        lead, orb = self.lead, self.lead.things[name]
        self.own = arm(self.session, CARRY, orb, {"belongEtsName": lead.level.script, "entityType": "InteractWeaponEntity",
                                                  "entityKey": lead.level.keys[name]})
        if self.own:
            self.carried = name
            lead.gone(lead.orbs[name][1])
            self.session.set_props(orb, {"visible": False})

    def drop(self):
        """The player has died: an orb is back at its place. A fall costs a revive too, as in the live game (from That1Guy, who played it). Where the
        server finds that there is no ground (comeback in prologue.py) it is our mistake: then the falls of this step cost nothing."""
        self.deaths += 1
        session, lead = self.session, self.lead  # the revives are for all of them
        if self.legendary and self.data and not self.over and not self.done:
            if lead.slips[0] != session.step:
                lead.slips = session.step, 0
            if not session.combat.killer and session.hole:
                left, lead.slips = lead.revives + lead.slips[1], (session.step, 0)
            else:
                left = lead.revives - 1
                if not session.combat.killer:
                    lead.slips = session.step, lead.slips[1] + 1
            if left < 0:
                lead.lost()
            elif left != lead.revives:
                lead.revives = left
                session.set_props(self.data, {"reviveTime": left})
        self.put_back()

    def put_back(self):
        """The orb that the player carries is at its place again."""
        if self.carried:
            lead = self.lead
            orb, glow = lead.things[self.carried], lead.orbs[self.carried][1]
            self.empty_hands()
            lead.create("SceneEffect", glow)
            self.session.set_props(orb, {"visible": True, "Interact_carryOwnerID": ""})

    def empty_hands(self):
        """The player does not carry the orb any more."""
        disarm(self.session, CARRY, self.own)
        self.carried = None

    def hand_in(self):
        """The orb is in its terminal."""
        orb, lead = self.carried, self.lead
        terminal, _, side = lead.orbs.pop(orb)
        self.empty_hands()
        lead.gone(orb, side + "塞球机以太效果", side + "以太流动效果")
        lead.create("SceneEffect", side + "塞球效果")
        self.session.set_props(lead.things[terminal], {"Status_state": DONE, "Interact_open": 0})
        lead.filled += 1

    def come(self, name, prefab_id, number, *way):
        """A group of enemies arrives."""
        *edge, seconds = way or (0.0,)
        arrival = None
        if seconds:
            alone = self.level[name]["Type"] == "Monster"  # the level script does not say where it comes from
            arrival = {enemies.BORN_TYPE: JUMPS if edge else WALKS, enemies.BORN_FROM: list(edge[0]) if alone else self.level.start(name)}, seconds
            if edge:
                arrival[0][enemies.BORN_EDGE] = list(edge[0])
        else:
            arrival = self.session.enemies.appears(prefab_id, self.level.position(name))
        self.session.enemies.come(name, [prefab_id] * number, self.level.position(name),
                                  math.radians(self.level.rotation(name)[1]), arrival, self.level.ids(name))

    def protect(self, enemy, on):
        """Whether nothing hurts an enemy."""
        enemy.immune = on
        self.session.set_props(enemy.eid, {"protectedParts": dict.fromkeys(("all", "body", *combat.weak_spots(enemy.prefab_id)), int(on))})

    def dead(self, names, left=0):
        """Whether these groups of enemies have come and are dead, but for so many. Without names, all of this step."""
        names = names or [group[0] for group in self.course["steps"][self.step].get("enemies", [])]
        return len(self.session.enemies.alive(names)) <= left and not any(
            what == "come" and args[0] in names for _, what, *args in self.events)

    def near(self, area):
        """Whether one of them is there."""
        return any(self.beside(area, one) for one in (self.session, *self.session.crew.here()))

    def beside(self, area, one):
        (x, y, z), (px, py, pz), (wide, high) = self.level.position(area), one.position, WIDE.get(area, (RANGE, HEIGHT))
        return math.hypot(px - x, pz - z) < wide and abs(py - y) < high

    def passed_by(self, now):
        """This step ends only when enemies are dead, and those that are here are: the player has gone by the area where the others notice him.
        They come nevertheless, or he would stand before a shut door for ever."""
        step = self.course["steps"][self.step] if self.course and self.step >= 0 else {}
        if "enemies" not in step or step.keys() & {"go", "orbs", "seconds", "boss"} or now < self.since + PATIENCE:
            return False
        waiting = {args[0] for _, what, *args in self.events if what == "come"}
        here = {*(step.get("until") or (group[0] for group in step["enemies"]))} - waiting
        return not self.session.enemies.alive(here) if here else False

    def beaten_before(self):
        """The enemies that the next step is about are dead already: he has shot them from afar and gone by the area where it begins."""
        steps, later = self.course["steps"], self.step + 1
        names = steps[later].get("until", ()) if later < len(steps) else ()
        there = {group.name for group in self.session.enemies.groups}
        return bool(names) and there.issuperset(names) and not self.session.enemies.alive(names)

    def happens(self, when, now):
        if when is None or isinstance(when, (int, float)):
            return now >= self.since + (when or 0)
        if isinstance(when, str):
            return self.near(when) or self.passed_by(now)
        return self.dead(when)

    def solo_choices(self, gameplay):
        """Resolve a playlist before using the solo transfer. Keep the menu's daily rotation."""
        rule = rules(gameplay)
        if rule.get("gamePlayListRotate"):
            today = self.today or rotation(rewards.today())
            selected = today.get(gameplay)
            entries = [selected] if selected else []
        else:
            entries = rule.get("gamePlayList") or []
        return [one for one in entries if self.known(one)]

    def launch(self):
        """Consume a local request once, after arriving in Haven. Keep normal activity locks."""
        import duels
        import fishing
        import frontlines
        import hardprey
        import publicevents
        gameplay, self.requested = self.requested, None
        selection, self.selection = self.selection, None
        is_cordon = rules(gameplay).get("gameplayType") == cordon.TYPE
        fixed = selection == 1 and game(gameplay) == "prey" and bool(hardprey.schedule(gameplay))
        if (selection and gameplay not in (fishing.ACTIVITY, duels.GAMEPLAY) and not is_cordon and not fixed
                and not (self.session.race.known(gameplay) and selection in self.session.race.tracks(gameplay))):
            self.session.log(f"activity {gameplay}: unavailable selection {selection}")
            return
        # Arena queues and the Iron final can have several maps. Accept a stage number
        # only when its parent activity names that map, and check the parent's locks.
        stage = None
        if not rules(gameplay):
            for key, rule in combat.table("ActivityRuleData").items():
                if rule.get("gameplayType") in missions.STAGE_EVENTS and gameplay in missions.maps(rule):
                    stage, gameplay = gameplay, int(key)
                    break
        if self.plan or self.gameplay or self.session.crew.host or self.session.conditions.locks.why(gameplay):
            self.session.log(f"activity {gameplay}: busy or locked")
            return
        if gameplay == duels.GAMEPLAY and rules(gameplay).get("gameplayType") == 28:
            if selection == 1:
                import cardmatch
                if not cardmatch.available(self.session) or not cardmatch.begin(self.session.duels):
                    self.session.log("Shadowshaper practice: locked, busy or missing a deck")
                return
            players = duels.opponents()
            if selection is None:
                selection = next((key for key, (pin, _, _) in players.items() if f"{pin}_1" == duels.TEACHER), None)
            player = players.get(selection)
            if (player and self.session.conditions.unlocked(rules(gameplay)["conditionID"])
                    and self.session.duels.saved["level"] >= player[1] and not self.session.duels.game):
                self.session.enter_space(*player[2])
            else:
                self.session.log(f"activity {gameplay}: opponent unavailable or locked")
            return
        if gameplay == fishing.ACTIVITY and rules(gameplay).get("gameplayType") == 33:
            landing = fishing.landings().get(selection or 1)
            if landing and self.session.conditions.unlocked(landing[1]["unlockCondition"]):
                space, marker = landing
                self.session.enter_space(space, list(marker["Position"]), 0.0)
            else:
                self.session.log(f"activity {gameplay}: pond unavailable or locked")
            return
        # Some opening fights have no ActivityRuleData row. They still have an area and a chapter lock.
        opening = next(frontlines.openings(gameplay), None) if rules(gameplay).get("gameplayType") in (None, 36) else None
        if opening:
            if self.session.conditions.unlocked(frontlines.UNLOCKED):
                self.session.frontlines.opening = opening[1]
                self.session.enter_space(opening[1][0], list(frontlines.event(gameplay)["position"]), 0.0)
            else:
                self.session.log(f"activity {gameplay}: Front Lines locked")
            return
        if rules(gameplay).get("gameplayType") == publicevents.TYPE:
            row = publicevents.destination(gameplay)
            if row and self.session.conditions.unlocked(publicevents.UNLOCKED):
                self.session.enter_space(row["bubbleID"], list(row["pos"]), 0.0)
            else:
                self.session.log(f"activity {gameplay}: public event unavailable or locked")
            return
        if stage is None and not rules(gameplay):
            if gameplay == training.SPACE:
                if missions.read(training.scripts()):
                    self.session.training.enter()
                return
            if gameplay in missions.PRACTICE:
                if route := missions.practice(gameplay):
                    self.session.next_practice = gameplay
                    self.session.enter_dungeon(gameplay, next(step["back"] for step in route if "back" in step))
                else:
                    self.session.log(f"practice {gameplay}: missing character course")
                return
            if gameplay in bootcamp.dungeons():
                lesson = bootcamp.lessons().get(gameplay)
                conditions = self.session.conditions
                if lesson and (not conditions.locks.on or not lesson.get("unlockCond") or conditions.unlocked(lesson["unlockCond"])):
                    bootcamp.begin(self.session, gameplay)
                else:
                    self.session.log(f"lesson {gameplay}: unavailable or locked")
                return
        if rules(gameplay).get("gamePlayList") or rules(gameplay).get("gamePlayListRotate"):
            choices = [one for one in self.solo_choices(gameplay) if not self.session.conditions.locks.why(one)]
            if not choices:
                self.session.log(f"activity {gameplay}: no unlocked local playlist entry")
                return
            gameplay = random.choice(choices)
        if rules(gameplay).get("gameplayType") in missions.EVENTS:
            dungeon = next((d for d in event_maps(gameplay) if stage is None or d == stage), None)
            if dungeon:
                self.session.enter_dungeon(dungeon)
            else:
                self.session.log(f"activity {gameplay}: no practice course")
            return
        if rules(gameplay).get("gameplayType") in missions.KINDS:
            dungeon = solo_mission(gameplay)
            if dungeon:
                self.session.enter_dungeon(dungeon)
            else:
                self.session.log(f"activity {gameplay}: no standalone mission")
            return
        if self.session.race.known(gameplay):
            self.plan = self.session.race.search(gameplay, selection)
        elif self.session.nine.known(gameplay):
            self.plan = self.climb(gameplay, False)
        elif self.known(gameplay):
            if is_cordon:
                if not self.session.cordon.solo(gameplay, selection):
                    self.session.log(f"activity {gameplay}: unavailable Cordon stage")
                    return
                self.voting = False
            self.plan = self.start(gameplay, fixed_prey=fixed)
        else:
            self.session.log(f"activity {gameplay}: no local course")
            return
        self.until = time.monotonic() + 2.0

    def tick(self, now):
        """Ten times a second."""
        self.fireteam.tick(now)
        if self.fresh:
            self.back()
        if self.requested and self.session.arrived and self.session.settled and self.session.spaceno == HAVEN and not self.session.dungeon:
            self.launch()
        if self.plan and now >= self.until:
            self.until = now + next(self.plan, math.inf)
        if not self.level or not self.session.arrived or self.session.position is None:
            return
        if self.cordon:
            self.session.cordon.tick(now)
        self.ironbar.tick(now)
        if self.boss:
            self.boss.tick(now)
        for event in self.events[:]:
            when, what, *args = event
            if self.happens(when, now):
                self.events.remove(event)
                getattr(self, what)(*args)
        if self.step < 0 or not self.course:
            return
        if now > self.burnt + 0.5:
            for one in (self.session, *self.session.crew.here()):
                if any(self.step < until and self.beside(area, one) for area, until in self.course.get("hurts", ())):
                    self.burnt = now
                    one.combat.wound(None, HURT, None)
        step = self.course["steps"][self.step]
        self.tell_more(step)
        if (self.near(step["go"]) or self.beaten_before() if "go" in step else self.filled >= step["orbs"] if "orbs" in step else
                now > self.since + step["seconds"] if "seconds" in step else self.boss.health <= 0 if "boss" in step else
                self.dead((), step.get("left", 0)) and ("until" not in step or self.dead(step["until"]))):
            self.next()


class Handlers(fireteams.Handlers):
    """The client's calls about activities, for GateSession."""
    def cs_Gameplay__GetMatchHealth(self, eid, gameplay, *rest):
        """The player has chosen an activity: how many others want to play it?"""
        self.entity_call("Gameplay.GetMatchHealthCB", gameplay, ENOUGH, eid=self.avatar_id)

    def cs_Gameplay__SetGamePlay(self, eid, gameplay, look=None, *rest):
        """look: MATCHING, he looks for more players. False: START, he goes with those he has (team_match of GameplayComponent.StartMatch). Where the page
        has just one button there is nothing."""
        self.strikes.match(gameplay, look is None or bool(look))

    cs_Gameplay__SetGamePlayWithRecruitment = cs_Gameplay__SetGamePlay

    def cs_MovingWallResult(self, eid, out, *rest):
        """Whether he got out of the small room of M11 (lethe.Room)."""
        if self.acts.room:
            self.acts.room.result(out)

    def cs_CrotaQTEStart(self, eid, *rest):
        """The screen of the clash with Crota is open (crota.Duel)."""

    def cs_CrotaQTESuccess(self, eid, *rest):
        if duel := self.crew.lead.acts.duel:
            duel.win(self)

    def cs_CrotaQTEFail(self, eid, *rest):
        if duel := self.crew.lead.acts.duel:
            duel.lose(self)

    def cs_Match__CancelMatch(self, eid, *rest):
        self.strikes.match(0)

    def cs_Match__ConfirmOperate(self, eid, ready, *rest):
        """READY or REJECT. The client shows who has said no, and closes the window after three seconds."""
        if ready and rest:
            self.cordon.preset(rest[0])
        self.strikes.ready = ready
        if party := self.strikes.party:
            party.said(self.strikes, 1 if ready else matches.FAILED)
        if not ready:
            self.strikes.match(0)

    def cs_Match__SyncMatchLoadingProgress(self, eid, percent, *rest):
        """The loading screen shows how far everybody is."""
        self.race.loaded = self.strikes.percent = percent
        for one in self.crew.others():
            one.entity_call("Match.SyncMatchLoadingProgress", {self.avatar_id.decode(): percent}, eid=one.avatar_id)
        self.entity_call("Match.SyncMatchLoadingProgress", {
            self.avatar_id.decode(): percent, **{eid.decode(): 100 for eid in self.race.racers if eid != self.avatar_id}}, eid=self.avatar_id)

    def cs_Dungeon__OnPlayerExitDungeon(self, eid, how=0, *rest):
        if how == fireteams.OWN and self.strikes.fireteam.together():  # "leave the activity and the fireteam"
            self.strikes.fireteam.quit(fireteams.ALONE)
        self.walk_out()

    def walk_out(self):
        if self.crew.goes_on():
            self.crew.door = True
            return
        self.go_out() if self.mission and not self.strikes.gameplay else self.strikes.exit()

    def cs_Gameplay__TryPlayAgain(self, eid, match=False, *rest):
        """CHALLENGE AGAIN on the result. The others of the fireteam are asked first (fireteams.py)."""
        self.strikes.again(match)

    def cs_Gameplay__TryExitDungeon(self, eid, again, *rest):
        """The door on the right of the screen: CHALLENGE AGAIN, CONFIRM, or the leader leaves with all (fireteams.py)."""
        if not again:
            self.strikes.fireteam.ask_leave()
        elif self.mission and not self.strikes.gameplay:
            self.enter_dungeon(self.mission)
        else:
            self.strikes.again(door=True)
