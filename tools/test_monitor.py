"""The operation of the key and its great eye (server/monitor.py): python -I tools/test_monitor.py [TABLES]
It needs runtime/levels, too."""
import collections
import os
import sys
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import missions  # noqa: E402
import monitor  # noqa: E402

DUNGEON = 210601
if not missions.script(DUNGEON):
    sys.exit("No level script of 210601 in runtime/levels: tools/gamedata.py makes it.")


def check(name, got, want):
    simfight.check(name, float(got), float(want))


def everybody(step):
    return [*step.get("enemies", ()), *(enemy for _, group, *_ in step.get("help", ()) for enemy in group)]


plan = missions.plan(DUNGEON)
who = collections.Counter(enemy[0] for step in plan for enemy in everybody(step))
check("everybody of the game's list, and nobody else", {k: v for k, v in who.items() if v} == {k: v for k, v in missions.listed(DUNGEON).items() if v}, True)
last = plan[-1]
check("the great eye is alone at first", [enemy[0] for enemy in last["enemies"]] == [monitor.BOSS], True)
shares = [share for share, _ in last["help"]]
check("the help comes with less and less health", all(a > b for a, b in zip(shares, shares[1:])), True)
check("no empty wave", all(group for _, group in last["help"]), True)
check("places that courses.py can use as keys", all(isinstance(enemy[1], tuple) for step in plan for enemy in everybody(step)), True)
for room, share in monitor.ROOMS.items():
    group = dict(last["help"])[share]
    check(f"three eyes in room {room}", len({tuple(enemy[1]) for enemy in group if "SpiderEye" in enemy[0]}), 3)
    check("near each other", max(monitor.math.dist(a[1], b[1]) for a in group for b in group) < 45, True)
ways = [step["at"] for step in plan if "go" in step]
check("the way goes down", [way[1] > 0 for way in ways] == [True, True, True, False, False], True)
check("the first eye is above, where one learns it", next(i for i, s in enumerate(plan) if any(monitor.BOSS == e[0] for e in s.get("enemies", ()))) < plan.index(next(s for s in plan if s.get("at") == ways[3])), True)
simfight.done()
