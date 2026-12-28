"""The operation of the compactor (dungeon 210501) and its Ogre. Nobody has recorded it.
From the client: the way, which the level script marks with numbered respawn points (特殊阶段复活点); the names of the groups, which say where they belong
("P1 bottom", "P2 middle", ...), and that the last fight has three waves (P2卡点怪1-, 2-, 3-).
Ours: which group waits at which of those points, and at what health of the Ogre the waves come."""
import math
import re

import missions

BOSS = "Gp_Compactor_Hive_Ogre_EyeBlast_Boss"
NEAR = 9.0  # metres
WAVES = (0.75, r"P2卡点怪1-|坚韧死灵"), (0.5, r"P2卡点怪2-"), (0.25, r"P2卡点怪3-")
STRAY = "重弹Elite巫师"  # a Wizard 95 m above the first room, where nobody can go
# The way: a respawn point, and the fights there (the names of their groups). Some hang up to 5 m above the floor. Below P1特殊阶段复活点3 there is
# none, so there it is the place of a group beside it
WAY = (
    ("P0特殊阶段复活点1", ()),
    ("P0特殊阶段复活点2", (r"P0队长前", r"P0(巫师|队长\d)")),
    ("P1特殊阶段复活点", (r"P1初始小怪",)),
    ("P1特殊阶段复活点1", (r"P1底层近战L$",)),
    ("P1特殊阶段复活点2", (r"P1底层近战L1",)),
    ("P1底层小怪L1", (r"P1底层小怪", r"坚韧队长")),
    ("P1特殊阶段复活点4", (r"P1中央中层",)),
    ("P1特殊阶段复活点5", (r"P1中层小怪R|P1中高层自爆R|狂暴堕落者追踪侦察机_2",)),
    ("P1特殊阶段复活点6", (r"P1中层小怪L|P1中高层自爆L|狂暴堕落者追踪侦察机_1",)),
    ("P1特殊阶段复活点7", ()),
    ("P1特殊阶段复活点9", (r"P1卡点(女巫|小怪|队长)|变异1",)),
    ("P1阶段复活点", (r"P1顶层近战怪|坚韧死灵", r"P1顶层近战", r"P1平台[12]|P1队长[1-4]", r"P1平台[34]|P1队长[5-8]", r"P1卡点怪1-", r"P1卡点怪2-|变异2", r"女巫miniboss|P1结尾虫瘤")),
    ("P3特殊阶段复活点", ()),
    ("P3特殊阶段复活点1", ()),
    ("P3特殊阶段复活点2", (r"P2底层小怪$|P2底层自爆$",)),
    ("P3特殊阶段复活点3", (r"P2底层小怪1|P2底层自爆1",)),
    ("P3特殊阶段复活点6", ()),
    ("P3特殊阶段复活点7", (r"P2中层(小怪|自爆)|追踪侦察机1?$",)),
    ("P3特殊阶段复活点8", (r"P2中层通道",)),
    ("P3特殊阶段复活点9", (r"P2上高层",)),
    ("P3特殊阶段复活点10", (r"P2高层中央|P2卡点(勇士|女巫|小怪)|变异3",)),
    ("P4特殊阶段复活点", ()),
    ("P2阶段复活点", (r"P2高层近战|P2高台|变异4",)))


def name(thing):
    return (thing.get("Edit") or {}).get("editName") or ""


def story(plan, things):
    """The course of the operation (missions.plan), along the respawn points."""
    points = {name(thing): tuple(missions.place(thing)) for thing in things.values()
              if thing["Type"].endswith("RebornPoint") or thing["Type"] == "BatchSpawn"}
    groups = [(name(thing), missions.place(thing)) for thing in things.values() if thing["Type"] in ("BatchSpawn", "Monster") and missions.place(thing)]
    # each stands around the point of his group. Both halves have two "tough Shriekers": those of part 1 are to the west
    who = [(min(groups, key=lambda group: math.dist(group[1], enemy[1]))[0], enemy) for step in plan for enemy in step.get("enemies", ())]
    fight, taken, steps = next(step for step in plan if "enemies" in step), set(), [plan[0]]

    def crowd(pattern, east=None):
        found = [number for number, (group, enemy) in enumerate(who) if number not in taken and group != STRAY and re.match(pattern, group)
                 and (east is None or (enemy[1][0] > 60) == east)]
        taken.update(found)
        return [who[number][1] for number in found]

    for number, (point, fights) in enumerate(WAY):
        spot, ahead = points[point], points[WAY[min(number + 1, len(WAY) - 1)][0]]
        back = spot, math.atan2(ahead[0] - spot[0], ahead[2] - spot[2]) if ahead != spot else math.pi / 2
        steps.append({"go": missions.GO, "at": spot, "range": NEAR, "back": back, "floor": spot[1] - 60})
        for pattern in fights:
            if enemies := crowd(pattern, number > 11):
                steps.append({**fight, "enemies": enemies})
    boss = [enemy for _, enemy in who if enemy[0] == BOSS]
    return [*steps, {**fight, "enemies": boss, "help": [(share, crowd(pattern)) for share, pattern in WAVES]}]
