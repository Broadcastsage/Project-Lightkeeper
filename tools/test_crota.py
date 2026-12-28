"""The Abyss of Crota's End (server/crota.py): python -I tools/test_crota.py [TABLES]
It needs runtime/levels, too."""
import collections
import os
import sys
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import crota  # noqa: E402
import missions  # noqa: E402

if not missions.script(crota.ABYSS):
    sys.exit("No level script of 200601 in runtime/levels: tools/gamedata.py makes it.")


def check(name, got, want):
    simfight.check(name, float(got), float(want))


plan = missions.plan(crota.ABYSS)
who = collections.Counter(enemy[0] for step in plan for enemy in step.get("enemies", ()))
check("everybody of the game's list, and nobody else", who == collections.Counter(missions.listed(crota.ABYSS)), True)
lit = [step for step in plan if any(state == crota.LIT for _, state in step.get("sets", ()))]
check("16 lanterns", len(lit), 16)
check("each lights up once", len({key for step in lit for key, _ in step["sets"]}), 16)
check("somebody waits at each", all(step["enemies"] for step in lit), True)
first = next(step for step in plan if "take" in step)
check("all are dark when he comes down", len(first["sets"]), 16)
check("he is brought down once", sum("take" in step for step in plan), 1)
at, far = None, []
for step in plan[plan.index(first):]:
    at = step.get("at", at)
    far += [crota.math.dist(at, enemy[1]) for enemy in step.get("enemies", ())]
print(f"the farthest enemy is {max(far):.0f} m from the lantern")
check("everybody is near", max(far) < 75, True)
check("the bridge is there at the end", plan[-1]["sets"][0][1] == crota.BRIDGE and "enemies" not in plan[-1], True)
check("places that courses.py can use as keys", all(isinstance(enemy[1], tuple) for step in plan for enemy in step.get("enemies", ())), True)
simfight.done()
