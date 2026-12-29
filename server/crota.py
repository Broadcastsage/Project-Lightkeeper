"""Crota's End, the raid (dungeons 200601 to 200604, 200605 to 200608 are the harder form): the Abyss, Ir Yut on hard and Crota.
docs/crota.md has more. The Abyss, from the client: the way along the 16 lanterns, the respawn points, the groups (each has the number of its lantern in its name) and how many of
each kind there are. The general plan left out most of the Thralls, because it did not know where they belong.
Ours: how many Thralls come at which lantern, that a lantern lights up as soon as he is there, and that the bridge at the end is there when
everybody is dead. In the game that takes the Chalice of Light, which players hand to each other, and the darkness slows them down."""
import collections
import math
import re

import missions

ABYSS, CROTA = (200601, 200605), (200604, 200608)  # normal, harder
IR_YUT = 200607  # only the harder roster includes the two phantoms
WIZARD, PHANTOM = "CE_Hive_Wizard_Default_Boss", "Wizard_Hive_Incarnation"
LANTERN, GROUP = re.compile(r"Hive光能灯笼(\d+)$"), re.compile(r"刷怪笼(\d+)-\d|刷怪笼-(?:勇士|锁台怪)(\d+)")
THRALL = re.compile("Thrall_Default")
DEEP = -500.0  # metres: the abyss is below that
NEAR = 12.0  # metres
BOSS, SOUL, HALF = "CE_Hive_Knight_Cleaver_Boss", "CE_Hive_Default_Oversoul_Boss", 0.5
DARK, LIT = 8192, 12288  # Status_state: CHARGING and CHARGE_END, HiveLamp.RefreshStateMaterial
BRIDGE = {"Status_state": 2, "enterActiveTime": 1.0, "leaveActiveTime": 0.0, "beginChangeProgress": 0.0, "maxChangeTime": 3.0}  # it has long been there


def name(thing):
    return (thing.get("Edit") or {}).get("editName") or ""


def number(label):
    """The lantern that a group belongs to, 16 for those of the last fight."""
    found = GROUP.match(label)
    return int(found[1] or found[2]) if found else 16


def story(plan, things):
    """The course of a part of the raid (missions.plan)."""
    dungeon = next(one for one in (*ABYSS, *CROTA, IR_YUT) if missions.script(one) is things)  # it is read only once
    if dungeon == IR_YUT:
        return ir_yut(plan)
    return abyss(plan, things, dungeon) if dungeon in ABYSS else crota(plan, things)


def ir_yut(plan):
    """Move the two incarnations from the approach to Ir Yut's fight. The half-health trigger is ours."""
    pair = [enemy for step in plan for enemy in step.get("enemies", ()) if enemy[0] == PHANTOM]
    boss = next((step for step in plan if step.get("enemies") and step["enemies"][0][0] == WIZARD), None)
    if len(pair) != 2 or boss is None:
        return plan
    steps = []
    for step in plan:
        if "enemies" in step:
            group = [enemy for enemy in step["enemies"] if enemy[0] != PHANTOM]
            if not group:
                continue
            if step is boss:
                step = {**step, "wards": [(HALF, pair, None)]}
            step = {**step, "enemies": group}
        steps.append(step)
    return steps


def spot_of(things, label):
    return next(tuple(missions.place(thing)) for thing in things.values() if name(thing) == label)


def crota(plan, things):
    """Outside first: his guards, Crota himself, the Oversoul. Then the inner arena, where he stands once more: the
    chest is there. The general plan had him last, but outside. Ours: at what health he goes."""
    fights = [step for step in plan if "enemies" in step]
    boss = next(step for step in fights if step["enemies"][0][0] == BOSS)
    soul = next(step for step in fights if step["enemies"][0][0] == SOUL)
    outside = [step for step in fights if step["enemies"][0][1][1] < DEEP and step not in (boss, soul)]
    inside = [step for step in fights if step["enemies"][0][1][1] > DEEP]
    stand, home = spot_of(things, "克洛塔"), spot_of(things, "外场复活点")
    back = home, math.atan2(stand[0] - home[0], stand[2] - home[2])
    steps = []
    for step in outside:
        spot = step["enemies"][0][1]
        steps += [{"go": missions.GO, "at": spot, "range": NEAR, "back": back, "floor": spot[1] - 60}, step]
    steps += [{"go": missions.GO, "at": stand, "range": NEAR, "back": back, "floor": stand[1] - 60}, {**boss, "until": HALF}, soul]
    points = {name(thing): tuple(missions.place(thing)) for thing in things.values() if re.match(r"内场复活点\d", name(thing))}
    spot, arena = points[max(points)], spot_of(things, "负剑者")  # the last one: on the way there, three of them have no ground
    back = spot, math.atan2(arena[0] - spot[0], arena[2] - spot[2])
    steps.append({"go": missions.GO, "at": spot, "range": NEAR, "back": back, "floor": spot[1] - 60, "take": back})
    last = {**boss, "starts": HALF, "enemies": [(BOSS, arena, 180.0), *boss["enemies"][1:]]}
    return [*steps, *inside, last]


def abyss(plan, things, dungeon):
    lanterns = {int(found[1]): (key, tuple(missions.place(thing))) for key, thing in things.items() if (found := LANTERN.match(name(thing)))}
    points = {missions.number(r"阶段复活点(\d+)", name(thing)): tuple(missions.place(thing)) for thing in things.values()
              if thing["Type"] == "ProcessRebornPoint"}
    groups = {key: (name(thing), tuple(missions.place(thing))) for key, thing in things.items() if thing["Type"] == "BatchSpawn"
              and missions.place(thing)[1] < DEEP}
    fight = next(step for step in plan if "enemies" in step)
    below = next(at for at, step in enumerate(plan) if "at" in step and step["at"][1] < DEEP)
    who = {n: [] for n in lanterns}
    for enemy in (enemy for step in plan[below:] for enemy in step.get("enemies", ())):
        if not THRALL.search(enemy[0]):
            who[number(min(groups.values(), key=lambda group: math.dist(group[1], enemy[1]))[0])].append(enemy)
    there = collections.Counter(enemy[0] for step in plan[:below] for enemy in step.get("enemies", ()))
    left = [kind for kind, count in sorted(missions.listed(dungeon).items()) if THRALL.search(kind) for _ in range(count - there[kind])]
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
