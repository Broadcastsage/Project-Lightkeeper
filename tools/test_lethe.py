"""Zauul and his great sword at the end of M11 (server/lethe.py), without the game: python -I tools/test_lethe.py [TABLES]
It needs runtime/levels, too."""
import os
import sys
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import lethe  # noqa: E402
import missions  # noqa: E402

plan = missions.plan(604601)
if not plan:
    sys.exit("No level script of 604601 in runtime/levels: tools/gamedata.py makes it.")


def check(name, got):
    simfight.check(name, float(bool(got)), 1.0)


fights = [step for step in plan if "enemies" in step]
duel = fights[-1]
check("Zauul is the last fight, alone", [enemy[0] for enemy in duel["enemies"]] == [lethe.BOSS])
check("the sword is no fight of its own", not any(enemy[0].startswith(lethe.SWORD) for step in fights for enemy in step["enemies"]))
check("it comes at half of his health and at 35 %", [(share, one[0][-1]) for share, (one,), _ in duel["wards"]] == [(0.5, "A"), (0.35, "B")])
check("six stand around him", len(duel["around"]) == 6)
opened = [names for _, (_, names) in duel["forms"].values()]
check("each form has six pieces of its own", [len(set(names)) for names in opened] == [6, 6] and not set(opened[0]) & set(opened[1]))

session, waits, props, spots, guarded = simfight.session(), [], [], [], []
session.dungeon, session.step, session.position = 604601, 0, (0.0, 0.0, 0.0)
session.fight, session.monsters[b"boss"], session.full[b"boss"] = [b"boss"], 1000.0, 1000.0
kinds = {b"boss": lethe.BOSS}
session.later = lambda wait, step, what: waits.append((wait, what))
session.set_props = lambda eid, known: props.append((eid, known))
session.set_attr = lambda eid, path, state, oper=None: spots.append((eid, path[1], state))
session.enemies.find = lambda eid: type("Enemy", (), {"prefab_id": kinds[eid], "eid": eid, "pos": (0.0, 0.0, 0.0), "walker": None})()
session.strikes.protect = lambda enemy, on: guarded.append((enemy.eid, on))
session.say = lambda line=None: None


def reinforce(enemies):
    for prefab, *_ in enemies:
        eid = prefab.encode()
        kinds[eid] = prefab
        session.monsters[eid] = 100.0
        session.helpers.append(eid)


session.reinforce = reinforce
acts = session.acts
acts.step, acts.wards = duel, list(duel["wards"])
check("above half nothing happens", acts.hurt(b"boss", 501.0) == 501.0 and not session.helpers)
check("at half he keeps that, and nothing hurts him", acts.hurt(b"boss", 300.0) == 500.0 and guarded == [(b"boss", True)])
sword = (lethe.SWORD + "A").encode()
check("the sword is there", session.helpers == [sword])
check("one sees it before one can hit it", [wait for wait, _ in waits] == [0.3, 1.6])
for _, what in waits:
    what()
check("it is visible, and not one blade", [known["CombatState_curState"] for eid, known in props if eid == sword] == ["visible"])
check("the pieces of its group open, no others", spots == [(sword, f"M11_Machete_P{k}", 1) for k in range(1, 7)])
props.clear(), spots.clear()
del session.monsters[sword]
for _, what in waits:
    what()
check("not when it is already broken", not props and not spots)
acts.gone(sword)
check("then he can be hurt again", guarded[-1] == (b"boss", False))
check("the second one at 35 %", acts.hurt(b"boss", 10.0) == 350.0 and session.helpers[-1].endswith(b"_B"))
acts.gone(session.helpers[-1])
check("and no third", acts.hurt(b"boss", 10.0) == 10.0)
simfight.done()
