"""Crota's End, the raid (dungeons 200601 to 200604): so far its first part, the Abyss. docs/crota.md has more.
From the client: the way along the 16 lanterns, the respawn points, the groups (each has the number of its lantern in its name) and how many of
each kind there are. The general plan left out most of the Thralls, because it did not know where they belong.
Ours: how many Thralls come at which lantern, that a lantern lights up as soon as he is there, and that the bridge at the end is there when
everybody is dead. In the game that takes the Chalice of Light, which players hand to each other, and the darkness slows them down."""
import collections
import math
import re

import missions

ABYSS = 200601
LANTERN, GROUP = re.compile(r"Hive光能灯笼(\d+)$"), re.compile(r"刷怪笼(\d+)-\d|刷怪笼-勇士(\d+)")
THRALL = re.compile("Thrall_Default")
DEEP = -500.0  # metres: the abyss is below that
NEAR = 12.0  # metres
DARK, LIT = 8192, 12288  # Status_state: CHARGING and CHARGE_END, HiveLamp.RefreshStateMaterial
BRIDGE = {"Status_state": 2, "enterActiveTime": 1.0, "leaveActiveTime": 0.0, "beginChangeProgress": 0.0, "maxChangeTime": 3.0}  # it has long been there


def name(thing):
    return (thing.get("Edit") or {}).get("editName") or ""


def number(label):
    """The lantern that a group belongs to, 16 for those of the last fight."""
    found = GROUP.match(label)
    return int(found[1] or found[2]) if found else 16


def story(plan, things):
    """The course of the Abyss (missions.plan)."""
    lanterns = {int(found[1]): (key, tuple(missions.place(thing))) for key, thing in things.items() if (found := LANTERN.match(name(thing)))}
    points = {missions.number(r"阶段复活点(\d+)", name(thing)): tuple(missions.place(thing)) for thing in things.values()
              if thing["Type"] == "ProcessRebornPoint"}
    groups = {key: (name(thing), tuple(missions.place(thing))) for key, thing in things.items() if thing["Type"] == "BatchSpawn"
              and missions.place(thing)[1] < DEEP}
    fight = next(step for step in plan if "enemies" in step)
    below = next(at for at, step in enumerate(plan) if "at" in step and step["at"][1] < DEEP)
    who = {n: [] for n in lanterns}
    for enemy in (enemy for step in plan[below:] for enemy in step.get("enemies", ())):
        who[number(min(groups.values(), key=lambda group: math.dist(group[1], enemy[1]))[0])].append(enemy)
    there = collections.Counter(enemy[0] for step in plan for enemy in step.get("enemies", ()))
    left = [kind for kind, count in sorted(missions.listed(ABYSS).items()) if THRALL.search(kind) for _ in range(count - there[kind])]
    hordes = sorted((number(label), label, spot, key) for key, (label, spot) in groups.items() if re.match(r"刷怪笼\d+-\d", label))
    for place, (n, _, spot, key) in enumerate(hordes):
        who[n] += missions.stand(left[place::len(hordes)], spot, missions.turn(things, things[key]))
    steps, back = plan[:below], None
    for n, (key, spot) in sorted(lanterns.items()):
        back = points.get(n) or back
        way = {"go": missions.GO, "at": spot, "range": NEAR, "back": (back, math.atan2(spot[0] - back[0], spot[2] - back[2])), "floor": spot[1] - 40}
        if n == 1:  # he would fall for a kilometre
            steps.append({**way, "at": back, "take": way["back"], "sets": [(other, DARK) for other, _ in lanterns.values()]})
        steps += [way, {**fight, "enemies": who[n], "sets": [(key, LIT)]}]
    bridge, door = (next((key, tuple(missions.place(thing))) for key, thing in things.items() if name(thing) == label)
                    for label in ("Hive组合超灵桥-结尾", "Hive克洛塔第一关关底大门"))
    return [*steps, {**steps[-2], "at": (door[1][0] - NEAR, *door[1][1:]), "back": (points[20], math.pi / 2), "sets": [(bridge[0], BRIDGE)]}]
