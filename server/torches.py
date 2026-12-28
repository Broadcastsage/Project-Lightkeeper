"""The operation of the torches (dungeon 210801) and its Minotaur. Nobody has recorded it.
From the client: three places with a big candelabrum each, a respawn point at two of them, and the names of the groups: "0-1" to "0-7" are there first,
"1-1" and so on belong to one of the places. The Minotaur has two arenas above them, with a spot to fight in each (boss战斗路径点).
Ours: the order of the places, that their groups come in three waves, that he is put at the beginning of each, and that the Minotaur is only in the
upper arena: in the game he goes from one to the other."""
import math
import re

import missions

NEAR = 14.0  # metres
WAVES = r"0-\d|初始", r"\d-\d", ""  # in this order; the last one is everybody else
HELP = 0.85, 0.7, 0.55, 0.4, 0.25  # the share of its health that the Minotaur has when more of them come


def name(thing):
    return (thing.get("Edit") or {}).get("editName") or ""


def place(spot):
    """Which of the places: 1 to 3 with the candelabra, 4 and 5 are the arenas of the Minotaur."""
    x, y, z = spot
    return 1 if y < 20 else 2 if y < 45 else 3 if y < 85 and z > 90 else 4 if y < 100 else 5


def story(plan, things):
    """The course of the operation (missions.plan), one place after the other."""
    points = {name(thing): tuple(missions.place(thing)) for thing in things.values() if thing["Type"] == "ProcessRebornPoint"}
    stands = {number: next(tuple(missions.place(thing)) for thing in things.values() if name(thing) == f"Raid烛台1-{number}") for number in (1, 2, 3)}
    groups = [(name(thing), missions.place(thing)) for thing in things.values() if thing["Type"] in ("BatchSpawn", "Monster") and missions.place(thing)]
    fights = [step for step in plan if "enemies" in step]
    last = next(step for step in reversed(fights) if any("GP_Torch" in enemy[0] for enemy in step["enemies"]))
    who = [(min(groups, key=lambda group: math.dist(group[1], enemy[1]))[0], enemy) for step in fights for enemy in step["enemies"]]
    boss = next(enemy for _, enemy in who if "GP_Torch" in enemy[0])
    arena = next(tuple(missions.place(thing)) for thing in things.values() if name(thing) == "boss战斗路径点2")
    steps = [plan[0]]
    for number, start in ((1, None), (2, "顺时针-复活点2"), (3, "顺时针-复活点3"), (4, "顺时针-复活点32"), (5, "复活点boss2")):
        spot = points.get(start) or stands[number]
        towards = stands.get(number, arena) if start else (45.0, 7.0, 66.0)
        back = spot, math.atan2(towards[0] - spot[0], towards[2] - spot[2])
        steps.append({"go": missions.GO, "at": spot, "range": NEAR, "take": back, "back": back, "floor": spot[1] - 60})
        for wave in WAVES if number < 5 else ():
            here = [enemy for group, enemy in who if enemy is not boss and place(enemy[1]) == number and next(w for w in WAVES if re.match(w, group)) is wave]
            if here:
                steps.append({**last, "enemies": here})
    rest = [enemy for _, enemy in who if enemy is not boss and place(enemy[1]) == 5]
    size = math.ceil(len(rest) / len(HELP))
    return [*steps, {**last, "enemies": [(boss[0], arena, *boss[2:])], "help": [(share, rest[n * size:(n + 1) * size]) for n, share in enumerate(HELP) if rest[n * size:]]}]
