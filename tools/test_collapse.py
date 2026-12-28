"""The operation of the collapse and its two Gladiators (server/collapse.py): python -I tools/test_collapse.py [TABLES]
It needs runtime/levels, too."""
import collections
import os
import sys
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import collapse  # noqa: E402
import missions  # noqa: E402

DUNGEON = 210701
if not missions.script(DUNGEON):
    sys.exit("No level script of 210701 in runtime/levels: tools/gamedata.py makes it.")


def check(name, got, want):
    simfight.check(name, float(got), float(want))


plan = missions.plan(DUNGEON)
who = collections.Counter(enemy[0] for step in plan for enemy in step.get("enemies", ()))
check("everybody of the game's list, and nobody else", who == collections.Counter(missions.listed(DUNGEON)), True)
bosses = [number for number, step in enumerate(plan) if any("GP_Collapse" in enemy[0] for enemy in step.get("enemies", ()))]
check("two Gladiators, each in a fight of its own", [len(plan[number]["enemies"]) for number in bosses] == [1, 1], True)
check("the last fight is the second one", bosses[-1], len(plan) - 1)
taken = [number for number, step in enumerate(plan) if "take" in step]
check("he is put at the beginning of each way, and into the first arena", len(taken), 3)
check("the second way begins after the first Gladiator", taken[2], bosses[0] + 1)
for number, stage in zip(bosses, collapse.RIM):
    boss = plan[number]["enemies"][0][1]
    check("nobody in this arena stands in the middle, where the floor is missing",
          all(abs(enemy[1][1] - boss[1]) < collapse.DEEP for step in plan[number - 1:number + 1] for enemy in step["enemies"]), True)
    check("he comes to the rim", plan[number - 2]["at"] == collapse.RIM[stage], True)
at, far = None, 0
for step in plan:
    at = step.get("at", at)
    far = max([far, *(abs(enemy[1][0] - at[0]) for enemy in step.get("enemies", ()))])
check("nobody waits on the other way", far < 60, True)
check("every point has a place to come back to", all("back" in step for step in plan[1:] if "go" in step), True)
simfight.done()
