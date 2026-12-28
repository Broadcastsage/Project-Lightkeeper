"""Two parts of the raid Crota's End (server/crota.py): python -I tools/test_crota.py [TABLES]
It needs runtime/levels, too."""
import collections
import os
import sys
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import crota  # noqa: E402
import missions  # noqa: E402

if not all(missions.script(one) for one in (*crota.ABYSS, *crota.CROTA)):
    sys.exit("A level script of 200601, 200604, 200605 or 200608 is not in runtime/levels: tools/gamedata.py makes it.")


def check(name, got, want):
    simfight.check(name, float(got), float(want))


for dungeon in crota.ABYSS:
    plan = missions.plan(dungeon)
    who = collections.Counter(enemy[0] for step in plan for enemy in step.get("enemies", ()))
    check("everybody of the game's list, and nobody else", who == collections.Counter(missions.listed(dungeon)), True)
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

for dungeon in crota.CROTA:
    final = missions.plan(dungeon)
    who = collections.Counter(enemy[0] for step in final for enemy in step.get("enemies", ()))
    want = collections.Counter(missions.listed(dungeon))
    check("Crota: everybody of the game's list, and he a second time", who - want == collections.Counter([crota.BOSS]) and not want - who, True)
    first, last = [at for at, step in enumerate(final) if any(enemy[0] == crota.BOSS for enemy in step.get("enemies", ()))]
    soul = next(at for at, step in enumerate(final) if any(enemy[0] == crota.SOUL for enemy in step.get("enemies", ())))
    chest = next(crota.missions.place(thing) for thing in missions.script(dungeon).values() if thing["Type"] == "UniversalTreasureBox")
    put = [at for at, step in enumerate(final) if "take" in step]
    check("Crota, the Oversoul, the inner arena, Crota again at the end", first < soul < put[0] < last == len(final) - 1 and len(put) == 1, True)
    check("he comes back with the health he had", final[first]["until"] == final[last]["starts"], True)
    check("he is put beside the arena, where there is ground", crota.math.dist(final[put[0]]["take"][0], chest) < 45, True)
    check("the last fight is where the chest is", crota.math.dist(final[last]["enemies"][0][1], chest) < 10, True)

simfight.done()
