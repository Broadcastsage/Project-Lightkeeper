"""Check the prepared boss stomps. python -I tools/test_boss_stamps.py [TABLES]"""
import os
import sys
from types import SimpleNamespace

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from simfight import check, done, session
import combat

player = session()
hits = []
player.combat.wound = lambda enemy, amount, skill: hits.append(amount)
tested = 0
for name, prefab in combat.table("BasePrefab/MonsterPrefab").items():
    stamp = prefab.get("Skill", {}).get("stampSkillID")
    if "Boss" not in name or stamp not in ("MS_Minotaur_01", "MS_Hydra_Torchhammer_00", "MS_Primeservitor_04"):
        continue
    blows = combat.blows(name, "1", 1)
    check(f"{name} assigned once", combat.named(name)[0].count(stamp), 1)
    if stamp not in blows:
        continue
    blow = blows[stamp]
    enemy = SimpleNamespace(prefab_id=name, pos=(0, 0, 0), yaw=0, in_sight=True, blows={stamp: blow},
                            rests=0, shoots=0, again={})
    if not blow.known:
        check(f"{name} unavailable", player.combat.blow(enemy, 1, 1) is None, True)
        continue
    tested += 1
    (_, frame), = blow.areas
    radius = frame["radius"]
    for distance, inside in ((radius - 0.1, True), (radius + 0.1, False)):
        check(f"{name} selection at {distance}", (player.combat.blow(enemy, distance, 1) == stamp), inside)
        player.position = (distance, 0, 0)
        hits.clear()
        player.combat.around(enemy, stamp, frame)
        check(f"{name} damage at {distance}", hits == [blow.damage[frame["frameId"]]] if inside else not hits, True)
    enemy.shoots = 2
    check(f"{name} cooldown", player.combat.blow(enemy, 1, 1) is None, True)
print(f"{tested} boss variants with prepared timelines")
done()
