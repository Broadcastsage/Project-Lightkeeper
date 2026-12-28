"""The operation of the torches and its Minotaur (server/torches.py): python -I tools/test_torches.py [TABLES]
It needs runtime/levels, too."""
import collections
import os
import sys
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import missions  # noqa: E402
import torches  # noqa: E402

DUNGEON = 210801
if not missions.script(DUNGEON):
    sys.exit("No level script of 210801 in runtime/levels: tools/gamedata.py makes it.")


def check(name, got, want):
    simfight.check(name, float(got), float(want))


def everybody(step):
    return [*step.get("enemies", ()), *(enemy for _, group, *_ in step.get("help", ()) for enemy in group)]


plan = missions.plan(DUNGEON)
who, wanted = collections.Counter(enemy[0] for step in plan for enemy in everybody(step)), collections.Counter(missions.listed(DUNGEON))
check("nobody who is not on the game's list", not who - wanted, True)
check("only some Hobgoblins are missing, as in the general plan", sum((wanted - who).values()) == 5 and all("Hobgoblin" in kind for kind in wanted - who), True)
last = plan[-1]
check("the Minotaur is alone at first, and the last", len(last["enemies"]) == 1 and "GP_Torch" in last["enemies"][0][0], True)
check("he has help", len(last["help"]) > 2 and all(group for _, group in last["help"]), True)
ways = [step for step in plan[1:] if "go" in step]
check("five places, one after the other", len(ways), 5)
at = 0
for step in plan[1:]:
    if "go" in step:
        at += 1
    check("everybody is in the place where he is", all(torches.place(enemy[1]) == at for enemy in everybody(step)), True)
check("places that courses.py can use as keys", all(isinstance(enemy[1], tuple) for step in plan for enemy in everybody(step)), True)
simfight.done()
