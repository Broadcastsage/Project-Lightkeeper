"""The operation of the collapse (dungeon 210701) and its two Gladiators. Nobody has recorded it.
From the client: two ways, each with numbered respawn points, turrets along it, a hall with enemies and a Gladiator at its end.
Ours: which group waits at which point, and that one is put at the beginning of each way: nothing in the level script leads there.
The floor in the middle of both arenas (BrokenAnimFloor) is missing: whatever state it gets, one falls through (docs/strikes.md). So the fights are
on the rim, where the Gladiators stand anyway. The respawn points of the arenas, and the mutants, belong to the middle and are moved up."""
import math
import re

import missions

NEAR = 9.0  # metres
RIM = {"复活点 (阶段)5": (41.0, 4.1, 45.0), "复活点 (阶段)9": (-187.0, 41.2, 430.0)}  # places with ground, measured in the game
DEEP = 5.0  # metres: who stands so far below the Gladiator is in the middle
STAGE, SIDE = "复活点 (阶段)", "特殊阶段复活点"
# The way: a respawn point, whether he is put there, and the fights (the names of their groups)
FIRST = (
    (STAGE + "2", True, ()),
    (SIDE + "1-0", False, (r"蝎型炮台_[17]$",)),
    (SIDE + "1-1", False, (r"蝎型炮台_[35]$",)),
    (SIDE + "1-3", False, (r"蝎型炮台_[28]$",)),
    (STAGE + "3", False, (r"蝎型炮台_[46]$", r"刷怪笼1-(Head巨像|狙击|十夫长|百夫长.前)")),
    (STAGE + "4", False, (r"刷怪笼1-(前面军团|盾兵|Head十夫长)|变异1", r"刷怪笼1-(军团|狗)", r"刷怪笼1-百夫长|勇士1")),
    (STAGE + "5", True, (r"变异2", r"角斗士1")))
SECOND = (
    (STAGE + "6", True, ()),
    (SIDE + "2-1", False, (r"蝎型炮台_[124]$",)),
    (SIDE + "2-3", False, (r"蝎型炮台_[356]$",)),
    (STAGE + "7", False, (r"方向2蝎型炮台|刷怪笼2-(狙击|百夫长中)", r"刷怪笼2-(军团|盾兵|百夫长.$|Head巨像)", r"刷怪笼2-(刀哥|近战|百夫长.楼梯)|变异3", r"刷怪笼2-|勇士2")),
    (STAGE + "9", False, (r"变异4", r"角斗士2")))


def name(thing):
    return (thing.get("Edit") or {}).get("editName") or ""


def raised(enemies, boss):
    """Those who would stand in the middle of an arena stand beside the Gladiator instead."""
    low = [enemy[1] for enemy in enemies if enemy[1][1] < boss[1] - DEEP]
    if not low:
        return enemies
    middle = [sum(axis) / len(low) for axis in zip(*low)]
    return [(kind, tuple(b + c - m for b, c, m in zip(boss, spot, middle)), *rest) if spot in low else (kind, spot, *rest)
            for kind, spot, *rest in enemies]


def story(plan, things):
    """The course of the operation (missions.plan), along the respawn points."""
    points = {name(thing): tuple(missions.place(thing)) for thing in things.values() if thing["Type"].endswith("RebornPoint")}
    groups = [(name(thing), missions.place(thing)) for thing in things.values() if thing["Type"] in ("BatchSpawn", "Monster") and missions.place(thing)]
    who = [(min(groups, key=lambda group: math.dist(group[1], enemy[1]))[0], enemy) for step in plan for enemy in step.get("enemies", ())]
    fight, steps, taken = next(step for step in plan if "enemies" in step), [plan[0]], set()
    for way, east in ((FIRST, True), (SECOND, False)):
        for number, (point, put, fights) in enumerate(way):
            spot = RIM.get(point, points[point])
            ahead = points[way[number + 1][0]] if number + 1 < len(way) else next(enemy[1] for group, enemy in who if re.match(fights[-1], group))
            back = spot, math.atan2(ahead[0] - spot[0], ahead[2] - spot[2])
            steps.append({"go": missions.GO, "at": spot, "range": NEAR, "back": back, "floor": spot[1] - 60, **({"take": back} if put else {})})
            for pattern in fights:
                found = [one for one, (group, enemy) in enumerate(who) if one not in taken and re.match(pattern, group) and (enemy[1][0] > -60) == east]
                taken.update(found)
                if found:
                    steps.append({**fight, "enemies": [who[one][1] for one in found]})
            if point in RIM:
                steps[-2] = {**steps[-2], "enemies": raised(steps[-2]["enemies"], steps[-1]["enemies"][0][1])}
    return steps
