"""The operation of the key (dungeon 210601) and its great eye, Motraks-2. Nobody has recorded it.
From the client: the way (复活点 1, 2, 3 and 9 of the level script), who is there, and that three rooms lie around the eye, A, B and C, with three
small eyes each at its walls.
Ours: that the rooms wake one after the other, at what health of the eye they do, and when
the others come. The general plan had most of the small eyes in two places, one in the other."""
import math
import re

import missions

BOSS = "GP_Key_Fallen_SpiderEye_Boss"
NEAR = 9.0  # metres
EYE = re.compile(r"([ABC])-监视之眼\d")
ROOMS = {"A": 0.8, "B": 0.55, "C": 0.3}  # the share of its health that the great eye has when a room wakes
MIDDLE = 0.95  # and when those come who stand around it
WIDE = 25.0  # metres from it to the walls of the middle


def name(thing):
    return (thing.get("Edit") or {}).get("editName") or ""


def story(plan, things):
    """The course of the operation (missions.plan), along the respawn points and with one room after the other."""
    points = {name(thing): tuple(missions.place(thing)) for thing in things.values() if thing["Type"] == "ProcessRebornPoint"}
    eyes = {tuple(missions.place(thing)): match[1] for thing in things.values() if (match := EYE.match(name(thing)))}
    fights = [step for step in plan if "enemies" in step]
    last = next(step for step in reversed(fights) if step["enemies"][0][0] == BOSS)
    first = fights[:next(number for number, step in enumerate(fights) if step["enemies"][0][1][1] < 0)]  # those above, where one learns it

    def go(number, to):
        spot = points[f"复活点 {number}"]
        return {"go": missions.GO, "at": spot, "range": NEAR, "back": (spot, math.atan2(to[0] - spot[0], to[2] - spot[2])), "floor": spot[1] - 40}

    boss, rooms, middle = last["enemies"][0], {room: [] for room in ROOMS}, []
    free = sorted((name(thing), key) for key, thing in things.items() if EYE.match(name(thing)))
    for enemy in (enemy for _, group, *_ in last["help"] for enemy in group):
        if "SpiderEye" in enemy[0]:  # the plan had put them where their guards are
            label, key = free.pop(0)
            rooms[label[0]].append((enemy[0], tuple(missions.place(things[key])), missions.turn(things, things[key])))
        elif math.dist(boss[1][::2], enemy[1][::2]) < WIDE:
            middle.append(enemy)
        else:
            rooms[eyes[min(eyes, key=lambda spot: math.dist(spot, enemy[1]))]].append(enemy)
    waves = [(MIDDLE, middle), *((share, rooms[room]) for room, share in ROOMS.items())]
    boss = boss[1]
    return [plan[0], go(1, points["复活点 2"]), go(2, first[0]["enemies"][-1][1]), *first, go(3, boss),
            *(step for step in fights[len(first):] if step is not last), go(9, boss),
            {**last, "enemies": last["enemies"][:1], "help": waves}]
