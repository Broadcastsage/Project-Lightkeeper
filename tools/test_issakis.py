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
enemy = SimpleNamespace(eid=boss, prefab_id=prefab)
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
done()
