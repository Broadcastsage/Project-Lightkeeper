"""Quest steps that want an enemy with less health (server/steps.py, Wound): python -I tools/test_quest_bosses.py [TABLES]
It needs runtime/levels, too."""
import os
import sys
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import combat  # noqa: E402
import quests  # noqa: E402
import steps  # noqa: E402

WANTED = {10232: 80, 20904: 35, 580931: 50, 630011: 81, 630015: 50, 640024: 81}  # quest -> the first share that it wants


def check(name, got, want):
    simfight.check(name, float(got), float(want))


def bosses(quest):
    nodes = quests.script(quest)["NodeData"]
    return sorted((key for key, node in nodes.items() if node["Type"] == "TaskMonitorHp"), key=lambda key: -nodes[key]["Param"]["hp"])


def begin(quest, key):
    session = simfight.session()
    session.create_in_space = lambda *args, **kwargs: f"enemy{len(session.guids):011d}".encode()
    session.remove_entity = lambda eid: session.monsters.pop(eid, None)
    session.timers, session.over = [], []
    session.quests.active()[str(quest)] = {"node": key, "done": []}
    session.quests.update = lambda number: work.custom()
    session.quests.finish = lambda number, node: session.over.append(node)
    work = steps.KINDS["TaskMonitorHp"](session.quests, quest, key, quests.script(quest)["NodeData"][key])
    work.later = lambda wait, what: session.timers.append(what)
    work.begin()
    return session, work


if not quests.script(630011) or not steps.level("Camp_KarstCave_Common"):
    sys.exit("No scripts of the quests, or no level scripts: tools/gamedata.py makes them.")
for quest, share in WANTED.items():
    session, work = begin(quest, bosses(quest)[0])
    check(f"{quest}: somebody is there", work.eid is not None, True)
    prefab = session.enemies.find(work.eid).prefab_id
    check(f"{quest}: a real one", prefab in combat.table("BasePrefab/MonsterPrefab"), True)
    check(f"{quest}: with all of its health", work.custom()["TaskMonitorHp_hp"], 100)
    full = session.full[work.eid]
    session.monsters[work.eid] = full * (share + 1.5) / 100
    session.timers.pop()()
    check(f"{quest}: not yet", len(session.over), 0)
    session.monsters[work.eid] = full * share / 100
    for _ in range(2):  # it looks, and then the enemy goes
        session.timers.pop()()
    check(f"{quest}: that is enough", len(session.over), 1)
    check(f"{quest}: and it is gone", len(work.group.members), 0)
check("the client can load their blows", len(simfight.session().quests.bosses()) >= len(WANTED), True)
first, second = bosses(630011)
session, work = begin(630011, second)
check("the same one comes back with what it had", work.custom()["TaskMonitorHp_hp"], 81)
work.leave()  # the player follows another quest, and then this one again
check("it goes when the player does something else", len(session.enemies.groups), 0)
work.begin()
check("and there is only one of it", sum(group.name == "quest 630011" for group in session.enemies.groups), 1)
session.monsters[work.eid] = 0.0
for _ in range(2):
    session.timers.pop()()
check("a dead one counts, too", len(session.over), 1)
simfight.done()
