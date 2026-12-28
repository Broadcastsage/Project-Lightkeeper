"""The last part of the raid with the Ahamkara (server/ahamkara.py): python -I tools/test_ahamkara.py [TABLES]
It needs runtime/levels, too."""
import collections
import math
import os
import sys
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import ahamkara  # noqa: E402
import missions  # noqa: E402

DUNGEONS = 200503, 200506
if not all(map(missions.script, DUNGEONS)):
    sys.exit("No level script of 200503 or 200506 in runtime/levels: tools/gamedata.py makes them.")


def check(name, got, want):
    simfight.check(name, float(got), float(want))


for dungeon in DUNGEONS:
    plan = missions.plan(dungeon)
    who = collections.Counter(enemy[0] for step in plan for enemy in step.get("enemies", ()))
    listed = collections.Counter(missions.listed(dungeon))
    listed[ahamkara.BOSS] += listed.pop(ahamkara.LISTED)
    print("missing:", dict(listed - who), "too many:", dict(who - listed))
    check("nobody else, but he comes twice", who - listed == collections.Counter([ahamkara.BOSS]), True)
    first, last = [at for at, step in enumerate(plan) if any(enemy[0] == ahamkara.BOSS for enemy in step.get("enemies", ()))]
    check("he is the first and the last", first == next(at for at, step in enumerate(plan) if "enemies" in step) and last == len(plan) - 1, True)
    check("he comes back with the health he had", plan[first]["until"] == plan[last]["starts"], True)
    chest = next(missions.place(thing) for thing in missions.script(dungeon).values() if thing["Type"] == "UniversalTreasureBox")
    check("he falls where the chest is", math.dist(plan[last]["enemies"][0][1], chest) < 10, True)
    check("the player is in the hall for it", "take" in plan[last - 1] and math.dist(plan[last - 1]["at"], chest) < 60, True)
    check("somebody in each fight", all(step["enemies"] for step in plan if "enemies" in step), True)
simfight.done()
