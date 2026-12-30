"""Issakis: check weak spots with the prepared raid level and MonsterWeakSpotData."""
import os
import sys
from types import SimpleNamespace

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from simfight import check, done, session
import combat
import missions
import tabernacle
import walker

s = session()
prefab = next(row["PrefabID"] for row in missions.script(200301).values()
              if row.get("Edit", {}).get("editName") == "至高监狱长")
spots = combat.weak_spots(prefab)
check("eleven targets and the core", set(spots) == {*tabernacle.SPOTS, tabernacle.CORE}, True)
boss = b"boss"
enemy = SimpleNamespace(eid=boss, prefab_id=prefab, walker=None)
s.fight, s.full[boss], s.monsters[boss], s.guids[boss] = [boss], 10000, 10000, 1
s.enemies.find = lambda eid: enemy
pending, states = [], []
s.later = lambda delay, step, action: pending.append(action)
s.set_attr = lambda eid, path, value: states.append(value)


def hit(name, amount):
    return s.acts.struck(boss, enemy, {combat.KEY_HIT_PART: spots[name]["activeBoneList"][0]}, amount)


for name in tabernacle.SPOTS:
    states.clear()
    s.acts.begin({"weak": [name], "until": 1 - tabernacle.SPOT})
    check("only the selected spot is open", s.acts.closed(boss) == set(spots) - {name}, True)
    check("the core is still closed", hit(tabernacle.CORE, 10000), 0)
    health = spots[name]["healthRate"] * s.full[boss]
    check("partial hit", hit(name, health / 2), 0)
    check("break stops at the next phase", hit(name, health), tabernacle.SPOT * s.full[boss])
    pending.pop()()
    check("late reveal cannot undo a break", states == [walker.BROKEN], True)

states.clear()
s.acts.begin({"weak": [tabernacle.SPOTS[0]], "until": 1 - tabernacle.SPOT})
pending.pop()()
check("intact spot opens normally", states == [walker.OPEN], True)
states.clear()
s.acts.begin({"core": tabernacle.CORE})
pending.pop()()
check("core opens", states == [walker.OPEN], True)
check("exposed core bonus", hit(tabernacle.CORE, 10), 10 * (1 + spots[tabernacle.CORE]["hitRatio"]))
check("leg now deals ordinary damage", hit(tabernacle.SPOTS[0], 10), 10)
falls = []
guest = session()
guest.arrived, guest.position = True, (1, 2, 3)
s.crew.guests = [guest]
s.combat.fall = lambda *back: falls.append(("host", back))
guest.combat.fall = lambda *back: falls.append(("guest", back))
rounds = [step for step in tabernacle.story(200301) if "weak" in step]
check("two weak phases", len(rounds), 2)
for step in rounds:
    falls.clear()
    s.back = step["back"]
    s.acts.begin(step)
    right = s.acts.open
    wrong = next(name for name in tabernacle.SPOTS if name != right)
    hit(wrong, 10)
    pending.pop()()
    hit(tabernacle.CORE, 10)
    hit(wrong, 0)
    s.acts.struck(boss, enemy, {combat.KEY_HIT_PART: "unknown"}, 10)
    check("no penalty before reveal or for unrelated hits", len(falls), 0)
    check("wrong target cannot hurt the boss", hit(wrong, 10), 0)
    check("both players fall at the arena", falls == [("host", tuple(s.back)), ("guest", tuple(s.back))], True)
    hit(right, 10000)
    hit(wrong, 10)
    check("late hit after the break is harmless", len(falls), 2)
done()
