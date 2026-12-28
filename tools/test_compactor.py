"""The operation of the compactor and its Ogre (server/compactor.py): python -I tools/test_compactor.py [TABLES]
It needs runtime/levels, too."""
import collections
import os
import sys
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import compactor  # noqa: E402
import missions  # noqa: E402

DUNGEON = 210501
things = missions.script(DUNGEON)
if not things:
    sys.exit("No level script of 210501 in runtime/levels: tools/gamedata.py makes it.")


def check(name, got, want):
    simfight.check(name, float(got), float(want))


def everybody(step):
    return [*step.get("enemies", ()), *(enemy for _, group, *_ in step.get("help", ()) for enemy in group)]


plan = missions.plan(DUNGEON)
who = collections.Counter(enemy[0] for step in plan for enemy in everybody(step))
listed = missions.listed(DUNGEON)
wrong = {kind: (who[kind], listed.get(kind, 0)) for kind in {**who, **listed} if who[kind] != listed.get(kind, 0)}
print("not as in the game's list:", wrong)
check("nobody who is not in the game's list", all(got < want for got, want in wrong.values()), True)
check("only the stray Wizard and five Thralls are missing", sum(want - got for got, want in wrong.values()), 6)
points = {tuple(missions.place(thing)) for thing in things.values() if thing["Type"].endswith("RebornPoint")}
ways = [step for step in plan if "go" in step]
check("every way but one leads to a respawn point of the level", sum(tuple(step["at"]) not in points for step in ways[1:]), 1)
hole = next(missions.place(thing) for thing in things.values() if compactor.name(thing) == "P1特殊阶段复活点3")
check("none to the one that has no floor", any(compactor.math.dist(step["at"], hole) < 1 for step in ways), False)
check("and one comes back there", all(step["back"][0] == step["at"] for step in ways[1:]), True)
check("the way is never long", max(compactor.math.dist(a["at"], b["at"]) for a, b in zip(ways, ways[1:])) < 95, True)
check("no fight without enemies", all(step["enemies"] for step in plan if "fight" in step), True)
check("nor with too many", max(len(step["enemies"]) for step in plan if "fight" in step) <= 20, True)
at = None
far = []
for step in plan:
    at = step.get("at", at)
    far += [compactor.math.dist(at, enemy[1]) for enemy in step.get("enemies", ())]
    far += [compactor.math.dist(at, enemy[1]) for _, group, *_ in step.get("help", ()) for enemy in group]
print(f"the farthest enemy is {max(far):.0f} m from the point")
check("all enemies are near", max(far) < 75, True)
ogre = plan[-1]
check("the Ogre is alone at first", [enemy[0] for enemy in ogre["enemies"]] == [compactor.BOSS], True)
check("three waves come", [len(group) for _, group in ogre["help"]] == [12, 13, 13], True)
check("the first with the tough Shriekers", sum("Shrieker" in enemy[0] for enemy in ogre["help"][0][1]), 2)
small = next(number for number, step in enumerate(plan) if "enemies" in step and "MiniBoss" in step["enemies"][0][0])
check("the Wizard ends part 1", plan[small + 1]["at"][0] > 20 and all(enemy[1][0] < 60 for step in plan[:small] for enemy in step.get("enemies", ())), True)
simfight.done()
