"""The great sword at the end of M11 (server/lethe.py), without the game: python -I tools/test_lethe.py [TABLES]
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


swords = [step for step in plan if step.get("enemies", [("",)])[0][0].startswith(lethe.SWORD)]
check("four stages, first to last", [step["enemies"][0][0][-1] for step in swords] == list("ABCD"))
check("each of them becomes visible, and only they", all("looks" in step for step in swords) and sum("looks" in step for step in plan) == 4)

session, waits, props = simfight.session(), [], []
session.dungeon, session.position, session.fight, session.monsters[b"sword"] = 604601, (0.0, 0.0, 0.0), [b"sword"], 100.0
session.full[b"sword"] = 100.0
session.later = lambda wait, step, what: waits.append((wait, what))
session.set_props = lambda eid, known: props.append((eid, known))
session.create_in_space = session.create_character = lambda *what, **more: b"thing"
session.enemies.find = lambda eid: type("Enemy", (), {"prefab_id": lethe.SWORD + "A", "eid": eid, "pos": (0.0, 0.0, 0.0)})()
for name in ("start_node", "end_node", "entity_call", "reinforce", "set_attr"):
    setattr(session, name, lambda *what, **more: None)
session.acts.bar = lambda boss: None
session.acts.begin({key: value for key, value in swords[0].items() if key in ("fight", "enemies", "looks")})
for _, what in waits:
    what()
check("the client gets both states, in order", [known["CombatState_curState"] for eid, known in props if "CombatState_curState" in known] == ["visible", "mergeFinish"])
props.clear()
del session.monsters[b"sword"]
for _, what in waits:
    what()
check("not when it is already dead", not props)
simfight.done()
