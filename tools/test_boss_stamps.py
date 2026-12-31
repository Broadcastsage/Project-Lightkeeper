"""Check the stomps and grenades of the bosses. python -I tools/test_boss_stamps.py [TABLES]"""
import os
import sys
from types import SimpleNamespace

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from simfight import check, done, session
import combat

player = session()
hits = []
player.combat.wound = lambda enemy, amount, skill: hits.append(amount)
count = {"stomp": 0, "reported": 0, "thrown": 0}
for name, prefab in combat.table("BasePrefab/MonsterPrefab").items():
    for skill in combat.extras(name):
        blows = combat.blows(name, "1", 1)
        check(f"{name} has {skill} once", sum(names.count(skill) for names in combat.named(name)), 1)
        if skill not in blows or not combat.table("SunshineData/MonsterSkillData/" + skill):
            continue
        blow, radius = blows[skill], combat.stamps(skill)
        enemy = SimpleNamespace(eid=b"boss", whom=None, prefab_id=name, pos=(0, 0, 0), yaw=0, in_sight=True, sees_him=lambda *who: True, blows={skill: blow}, rests=0, shoots=0, again={},
                                strike=[], gun=True, parts=[])
        if skill in combat.secret(name)[1]:  # SECRET says from where
            continue
        spans = ((blow.least - 0.1, False), (blow.least, True), (blow.reach - 0.1, True), (blow.reach + 0.1, False))
        for away, inside in spans[0 if blow.least else 1:]:
            check(f"{name} selection of {skill} at {away}", player.combat.blow(enemy, away, 1) == skill, inside)
        if radius:
            count["stomp"] += 1
            check(f"{name} stamps as far as it hurts", blow.reach, radius)
            areas = [frame for _, frame in blow.areas if blow.damage.get(frame["frameId"])]
            for frame in areas:
                far = frame["radius"]
                for away, inside in ((far - 0.1, True), (far + 0.1, False)):
                    player.position = (0, 0, away)
                    hits.clear()
                    player.combat.around(enemy, skill, frame)
                    check(f"{name} damage at {away}", hits == ([blow.damage[frame["frameId"]]] if inside else []), True)
            if not areas:  # the client reports whom it has hit
                count["reported"] += 1
                player.enemies.find, frame = lambda eid: enemy, next(frame for frame, cost in blow.damage.items() if cost)
                hits.clear()
                player.combat.struck(enemy.eid, skill, frame, [{"targetID": player.avatar_id.decode()}])
                check(f"{name} damage as reported", hits == [blow.damage[frame]], True)
        else:
            count["thrown"] += 1
            player.position = (0, 0, 20)
            player.combat.strike(enemy, skill, 1)
            shots = [call for call in enemy.strike if call[1] == player.combat.fire]
            check(f"{name}: one grenade of each volley counts", sum(len(call) > 6 for call in shots), len({call[0] for call in shots}))
            check(f"{name} throws something that hurts", bool(shots) and any(call[5] > 0 for call in shots), True)
            if count["thrown"] == 1:
                sim = session()
                sim.position = player.position
                ids, damage = [], []
                sim.entity_call = lambda method, data, **kw: ids.append(data["cidList"][0][combat.KEY_ID])
                sim.combat.wound = lambda enemy, amount, skill: damage.append(amount)
                grenade = next(call[6] for call in shots if len(call) > 6)
                enemy.strike = []
                for _ in range(100):
                    for thrown in (grenade, None, None):
                        sim.combat.fire(enemy, skill, {}, 100.0, thrown)
                    sim.combat.go_on(enemy, float("inf"))
                check("all grenades visible", len(set(ids)), 300)
                check("no stale grenades", len(sim.combat.bullets), 0)
                for cid in ids:
                    sim.combat.hit(cid)
                check("one hit per volley even with late reports", len(damage), 100)
                for _ in range(3):
                    sim.combat.fire(enemy, "ordinary", {}, 10.0)
                for cid in ids[-3:]:
                    sim.combat.hit(cid)
                check("all ordinary shots count", len(damage), 103)
            for moved, share in ((0, 1.0), (0.99, 0.5), (1.1, 0)):  # he stays, or gets away from where it lands: so many of its ranges
                bullet = next(frame["bulletID"] for frame in combat.frames(combat.table("SunshineData/MonsterSkillData/" + skill)["skillList"])
                              if frame.get("Type") in combat.BULLETS)
                data = combat.table("BulletData")[bullet]
                enemy.strike, player.position, _ = [], (0, 0, 20), hits.clear()
                player.combat.fire(enemy, skill, {}, 100.0, bullet)
                check(f"{name}: one grenade is in the air", len(enemy.strike), 1)
                player.position = (0, 0, 20 + moved * data["boomRange"])
                enemy.strike[0][1](*enemy.strike[0][2:])
                check(f"{name}: what it costs {moved} ranges away", abs(sum(hits) - 100 * share) < 2 and len(hits) == bool(share), True)
            check(f"{name} throws again later", enemy.again[skill] >= 1 + blow.seconds + combat.RARELY and skill in combat.rare(name), True)
        enemy.shoots = 2
        check(f"{name} cooldown of {skill}", player.combat.blow(enemy, blow.reach - 0.1, 1) is None, True)
for skill in "MS_Sphinx_Spear_Beacon", "MS_Wizard_Default_03", "MS_Psion_Sniperrifle_02":  # they cost nothing
    if combat.table("SunshineData/MonsterSkillData/" + skill):
        check(f"nobody uses {skill}", [name for name in combat.table("BasePrefab/MonsterPrefab") if skill in combat.extras(name)] == [], True)
check("each of them is loaded for the tables", {skill for name in combat.bosses() for skill in combat.extras(name)} ==
      {skill for name in combat.table("BasePrefab/MonsterPrefab") for skill in combat.extras(name)}, True)
print(count)
done()
