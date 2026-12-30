"""Solo Rift combat. Section numbers and enemy families are from the installed maps. Group sizes are local estimates."""
import collections
import math
import re

import combat

STATION, STARS = 301301, 301401
CORE = "Vex_Stars_Vex_CoreMind_Boss"
WIZARD = "Station_Explore_Hive_Wizard_Default_MiniBoss"


def group(dungeon, name):
    """Use a named specialist where possible. A regular spawn is a pair."""
    if dungeon == STATION:
        prefix = "Station_Explore_Hive_"
        if "欧哥" in name:
            kinds = ["Ogre_Default_Head"]
        elif "精英" in name:
            kinds = ["Acolyte_Shredder_Elite"]
        elif "boss" in name:
            kinds = ["Wizard_Default_MiniBoss"]
        elif "首领" in name:
            kinds = ["Knight_Cleaver_Head"]
        else:
            kinds = ["Thrall_Default_Normal", "Acolyte_Shredder_Elite"]
    else:
        prefix = "Vex_Stars_Vex_"
        if "狙" in name:
            kinds = ["Hobgoblin_LineRifle_Elite"]
        elif "head" in name:
            kinds = ["Minotaur_LaserRifle_Head"]
        elif "elite" in name or "boss" in name:
            kinds = ["Harpy_LaserRifle_Elite"]
        else:
            kinds = ["Goblin_SlapRifle_Normal", "Fanatic_SlapRifle_Normal"]
    models = combat.table("BasePrefab/MonsterPrefab")
    return [prefix + kind for kind in kinds if prefix + kind in models]


def route(dungeon, fighters, returns, who, start):
    """Visit each section once. The two isolated Vex rooms come before the Core Mind arena."""
    rooms, waves = collections.defaultdict(list), {}
    for key, (name, folder, spot) in fighters.items():
        found = re.match(r"(\d+)-" if dungeon == STATION else r".*-LV(\d+)$", folder)
        if not found:  # Station's out-of-combat replacements
            continue
        if key not in who:
            if "分身" in name or "重复刷新" in name:
                continue
            crew = group(dungeon, name)
            if not crew:
                continue
            who[key] = crew
        room = int(found[1])
        # LV5-2 includes a group on the lower floor. Visit it before going up to the second platform.
        upper = dungeon == STARS and room == 5 and spot[1] > 365
        rooms[room, upper].append(key)
        wave = re.search(r"LV\d+-(\d+)-", name) if room in (3, 4, 5, 12) else None
        waves[key] = int(wave[1]) if wave else int(CORE in who[key] or WIZARD in who[key])

    at, back, course = start, [], []

    def distance(key):
        return waves[key], math.dist(at, fighters[key][2]), key

    for room in sorted(rooms, key=lambda pair: (pair[0] == 6, pair)):
        pending = rooms[room]
        if course and returns:
            # Start the next section on a return point near its first group, including across the gaps.
            first = min(pending, key=distance)
            point = min(returns, key=lambda k: math.dist(returns[k][2], fighters[first][2]))
            if point not in back:
                back.append(point)
                at = returns[point][2]
        while pending:
            key = min(pending, key=distance)
            pending.remove(key)
            at = fighters[key][2]
            course.append((room, waves[key], 0, len(back), key))
    return course, back
