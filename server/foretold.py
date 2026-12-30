"""The end of the last mission of the main story (M13, dungeon 604701): the arena, two dreams and the way out. Nobody has recorded it. docs/missions.md

From the level script, whose names tell the order: in the arena Njorun's puppet fights, with six groups of soldiers, left and right. A portal leads into the
Chalice. The first dream has four triggers and something to take at its end, the second one Harrow, eight more puppets and something to take. Behind that are
the last four groups, a way out, and in the arena the circle that is to bring Njorun back, which can be shot.
From the client: both films in which he draws a sword leave him looking south, as each dream does at its end; in a third one a hand grabs him.
The sword of M13 is in the client, too, and the circle names its blows as what hurts it.
Ours: that he has it only there, that shots hurt the circle as well, which film belongs where, at what health of the puppet the soldiers come, and that the puppets of the second dream and Njorun's phantom only stand there.
Harrow's shield, the blow against which it helps, and the attacks of the phantom are missing."""
import math

import missions

PUPPET, PHANTOM = "M13_Cabal_Psion_SniperRifle_MiniBoss", "M13_Cabal_Ahamkara_Boss"
ARENA, HARROW, EGG, PORTAL, OUT = "阶段复活点-Boss外场1", "哈罗", "可破坏物-龙蛋", "场景模型特效-进入圣杯传送门", "触发器-圣杯内触发退出2"
FIRST, SECOND, HAND = "阶段复活点-Boss内场一2", "阶段复活点-Boss内场二4", "阶段复活点-Boss内场一抓手5"  # where he comes back to life
DREAM = [("触发器-梦境1触发1", FIRST), ("触发器-梦境1触发2", FIRST), ("触发器-梦境1触发3", HAND)]  # where he goes, and where he comes back
TAKES = "交互物-内场1交互", "交互物-内场2交互"
FILMS, GRAB, OUTRO = ("iec_m13_bajian_001", "iec_m13_bajian_002"), "cj_m13_zhuazhuwanjia", "gc_iec_m13_outro"
ROWS = [("触发器-梦境2尼奥伦出场", ()), ("触发器-生成傀儡1", (1, 2)), ("触发器-生成傀儡2", (3, 4)), ("触发器-生成傀儡3", (5, 6, 7, 8))]  # and who appears there
SOLDIERS = [f"刷怪笼-{side}场士兵{number}" for number in (1, 2, 3) for side in "左右"]
EXITS = [f"刷怪笼-内场出口怪{number}" for number in (1, 2, 3, 4)]
SHARES = 0.9, 0.75, 0.6, 0.45, 0.3, 0.15  # of the puppet's health
WEST = -1880.0  # beyond that x is the arena, and behind it the dreams
NEAR, DEEP = 6.0, 25.0  # metres
STRONG, EMPTY = "Common_Cabal_Gladiator_Cleaver_Elite", "s3127"  # as much health as this one has; the model that the level script gives to the circle
SWORD = "10031"  # SkillLiteTransformData: that of M13. The circle names its two skills (effectSkillList) as those that hurt it
BUTTON = 41  # InteractData: "Take"
STATUES = [f"移动平台-旋转雕像{number}" for number in (1, 2, 3)]
HELD, PULLS = 30.0, 60.0  # seconds: the film of the hand takes 25. In the others he pulls the sword out by pressing a button again and again, which the client
# sees to; it says so when he is done
LONGEST = 180.0  # seconds, then it goes on by itself


def named(things):
    return {(thing.get("Edit") or {}).get("editName"): key for key, thing in things.items() if missions.place(thing)}


def platforms(found, things):
    """The statues between the parts of the first dream: they are there from the start (missions.platforms)."""
    keys = named(things)
    return {**found, **{keys[name]: (missions.STAY, [tuple(missions.place(things[keys[name]]))]) for name in STATUES if name in keys}}


def story(plan, things):
    """The course of the mission (missions.plan): its way to the arena as it is, then this. If the level script lacks something, it stays the general one:
    it is the last mission of the story, and one has to be able to finish it."""
    keys = named(things)
    puppets = [f"尼奥伦的傀儡{number}" for _, numbers in ROWS for number in numbers]
    goals = [name for name, _ in (*DREAM, *ROWS)]
    if not {ARENA, HARROW, EGG, PORTAL, OUT, FIRST, SECOND, HAND, "尼奥伦的傀儡", *TAKES, *SOLDIERS, *EXITS, *puppets, *goals} <= keys.keys():
        return plan

    def spot(name):
        return tuple(missions.place(things[keys[name]]))

    def back(name):
        return spot(name), math.radians(missions.turn(things, things[keys[name]]))  # an enemy's direction is in degrees

    def go(name, home, **more):
        return {"go": missions.GO, "at": spot(name), "range": NEAR, "back": back(home), "floor": min(spot(name)[1], spot(home)[1]) - DEEP, **more}

    def one(name):
        thing = things[keys[name]]
        return thing["PrefabID"], spot(name), missions.turn(things, thing)

    def take(name, home):
        return {"hold": LONGEST, "text": missions.GO, "at": spot(name), "waves": [], "lines": (), "unmarked": True, "gathers": (BUTTON, [keys[name]]),
                "back": back(home), "floor": spot(name)[1] - DEEP}

    way = [step for step in plan if step.get("movie") not in (*FILMS, OUTRO)]
    start = next(at for at, step in enumerate(way) if "at" in step and step["at"][0] < WEST)
    crowd = {name: [] for name in (*SOLDIERS, *EXITS)}
    for step in way[start:]:
        for enemy in step.get("enemies", ()):
            if enemy[0] not in (PUPPET, PHANTOM):
                near = min((math.dist(spot(name), enemy[1]) for name in crowd), default=0.0)
                same = [name for name in crowd if math.dist(spot(name), enemy[1]) < near + 2.0]
                crowd[min(same, key=lambda name: len(crowd[name]))].append(enemy)
    fight = next(step for step in way[start:] if "enemies" in step)
    arena = {"back": back(ARENA), "floor": spot(ARENA)[1] - DEEP}
    steps = [*way[:start], {**go(ARENA, ARENA), "back": way[start].get("back", back(ARENA))},
             {**fight, **arena, "enemies": [one("尼奥伦的傀儡")], "wards": [(share, crowd[name], None) for share, name in zip(SHARES, SOLDIERS) if crowd[name]]},
             {"go": missions.GO, "at": spot(PORTAL), "range": NEAR, **arena, "sets": [(keys[PORTAL], None)]}]
    steps += [go(name, home, **({"take": back(FIRST)} if at == 0 else {})) for at, (name, home) in enumerate(DREAM)]
    steps += [take(TAKES[0], HAND), {"movie": FILMS[0], "timeout": PULLS}, {"movie": GRAB, "timeout": HELD}]
    thing = things[keys[HARROW]]
    harrow = {"prefabID": thing["PrefabID"], "etsName": thing["script"], "entityKey": keys[HARROW], "mapDataID": "", "position": spot(HARROW),
              "yaw": missions.turn(things, thing)}
    row, phantom = [], (PHANTOM, (spot(TAKES[1])[0], spot(TAKES[1])[1], spot(TAKES[1])[2] - 40.0), 0.0)
    for at, (name, numbers) in enumerate(ROWS):
        row += [one(f"尼奥伦的傀儡{number}") for number in numbers]
        steps.append(go(name, SECOND, **({"take": back(SECOND), "people": [harrow]} if at == 0 else {"stands": [phantom, *row]})))
    steps += [take(TAKES[1], SECOND), {"movie": FILMS[1], "timeout": PULLS}]
    first, out = spot(EXITS[0]), spot(OUT)
    home = first, math.atan2(out[0] - first[0], out[2] - first[2])
    for at, name in enumerate(EXITS):
        way_out = {"back": home, "floor": first[1] - DEEP}
        steps.append({"go": missions.GO, "at": spot(name), "range": NEAR, **way_out, **({"take": home, "people": []} if at == 0 else {})})
        if crowd[name]:
            steps.append({**fight, **way_out, "enemies": crowd[name]})
    steps += [{"go": missions.GO, "at": out, "range": NEAR, "back": home, "floor": first[1] - DEEP},
              {"hold": LONGEST, "text": missions.GO, "at": spot(EGG), "waves": [], "lines": (), "unmarked": True,
               "breaks": [(keys[EGG], things[keys[EGG]]["Type"], spot(EGG))], "kind": STRONG, "look": EMPTY, "wields": (SWORD, keys[TAKES[1]]),
               "take": back(ARENA), **arena}]
    return [*steps, {"movie": OUTRO}]
