"""The bosses of the strike "Apadana" (server/apadana.py): python -I tools/test_apadana.py [TABLES]
It needs runtime/levels, too."""
import collections
import os
import sys
import types
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import apadana  # noqa: E402
import combat  # noqa: E402
import missions  # noqa: E402
import walker  # noqa: E402

DUNGEON = 300701
if not missions.script(DUNGEON):
    sys.exit("No level script RSS6 in runtime/levels: tools/gamedata.py makes it.")


def check(name, got, want):
    simfight.check(name, float(got), float(want))


def everybody(step):
    return [*step.get("enemies", ()), *(enemy for _, group, *_ in (*step.get("help", ()), *step.get("wards", ())) for enemy in group)]


plan = missions.plan(DUNGEON)
fights = [step for step in plan if "fight" in step]
who = collections.Counter(enemy[0] for step in fights for enemy in everybody(step))
wrong = {kind: (who[kind], number) for kind, number in {**dict.fromkeys(who, 0), **missions.listed(DUNGEON)}.items() if who[kind] != number}
print("not as in the game's list:", wrong)
check("everybody of the game's list, and nobody else", len(wrong), 0)
places = [(kind, place) for step in fights for kind, place, *_ in everybody(step)]
check("somebody in each fight", all(step["enemies"] for step in fights), True)
check("nobody twice in one place", len(places), len(set(places)))


def fight(word):
    return next(step for step in fights if any(word in enemy[0] for enemy in step["enemies"]))


captain, shadow, tentacles = fight("MiniBoss"), fight("Boss_Shadow"), next(step for step in fights if "stands" in step)
check("the captain is the first of his fight: only of him are shares asked", "MiniBoss" in captain["enemies"][0][0], True)
check("six keepers protect him", sum(len(group) for _, group, _ in captain["wards"]), 6)
check("from the start", captain["wards"][0][0], 1)
check("fewer and fewer shares", all(a[0] > b[0] for a, b in zip(captain["wards"], captain["wards"][1:])), True)
check("the shadow has 20 helpers", sum(len(group) for _, group in shadow["help"]), 20)
check("the boss watches his tentacles", tentacles["stands"][0][0].endswith("BFG_Boss"), True)
check("and is the last fight", plan[-1]["enemies"][0][0].endswith("BFG_Boss"), True)
check("nobody goes back to the bridge", sum("take" in step and step["take"][0][1] > 440 and step["take"][0][1] < 460 for step in plan), 0)
order = [next(number for number, step in enumerate(plan) if step is one) for one in (captain, shadow, tentacles)]
check("in this order", order == sorted(order), True)
# the captain, in a session: nothing hurts him while two keepers live
session = simfight.session()
session.protected = []
session.enemies.find = lambda eid: eid
session.strikes.protect = lambda enemy, on: session.protected.append(on)
session.reinforce = lambda enemies: session.helpers.extend([f"{len(session.helpers) + number:016d}".encode() for number in range(len(enemies))])
boss = b"boss000000000000"
session.fight, session.helpers, session.full[boss], session.monsters[boss] = [boss], [], 100.0, 100.0
acts = session.acts
acts.step, acts.wards, acts.cries = captain, list(captain["wards"]), []
acts.guard()
check("protected", session.protected == [True] and len(acts.guards) == 2, True)
for left in (66.0, 33.0):
    for eid in list(acts.guards):
        acts.guards.discard(eid)
    check(f"a great blow stops at {left:.0f}", acts.hurt(boss, 1.0), left)
    check("and two more come", len(acts.guards), 2)
check("after the last ones he can die", acts.hurt(boss, 0.0), 0)
# the eyes of a tentacle: only the one at its top is open
session = simfight.session()
made = {}
create, session.create_in_space = session.create_in_space, lambda kind, props, place: made.update(props) or b"a tentacle"
eid = session.create_monster(apadana.TENTACLE, (0.0, 0.0, 5.0), 0.0, 1000.0)
session.create_in_space = create
states = {name: spot["state"] for name, spot in made["WeakSpot_weakSpotData"].items()}
eye = combat.EYE[apadana.TENTACLE]
check("one eye is open", [name for name, state in states.items() if state == walker.OPEN] == [eye], True)
check("the six others are shut", len(combat.shut(apadana.TENTACLE)), 6)
enemy = types.SimpleNamespace(prefab_id=apadana.TENTACLE)
bones = combat.weak_spots(apadana.TENTACLE)


def costs(name):
    return session.acts.struck(eid, enemy, {combat.KEY_HIT_PART: bones[name]["activeBoneList"][0]} if name else None, 10.0)


check("a shot into the open eye", costs(eye), 60)
check("into a shut one", costs("GH2_Ahamkara_Tentacle_WS1"), 10)
check("something that is no shot", costs(None), 10)
simfight.done()
