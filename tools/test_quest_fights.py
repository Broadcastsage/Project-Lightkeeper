"""Fights that a quest step only waits for (server/fights.py): python -I tools/test_quest_fights.py [TABLES]
It needs runtime/levels, too. A level script that is missing is passed over."""
import collections
import os
import sys
from unittest.mock import Mock
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import combat  # noqa: E402
import fights  # noqa: E402
import holds  # noqa: E402
import quests  # noqa: E402
import steps  # noqa: E402


def same(name, got, want):
    if got != want:
        print(f"  {name}: {got!r}, not {want!r}")
    simfight.check(name, float(got == want), 1.0)


def crew(race, name):
    return dict(collections.Counter(prefab.removeprefix(f"Common_{race}_") for prefab in fights.crew(race, name) or ()))


same("numbers and ranks", crew("Cabal", "A15 军团3N 辅助1E"), {"Legionary_SlugRifle_Normal": 3, "Psion_SniperRifle_Elite": 1})
same("without a space", crew("Fallen", "24队长1E飞机3N"), {"Captain_Blade_Elite": 1, "Shank_Pistol_Normal": 3})
same("one sniper", crew("Cabal", "F刷怪-波1狙击"), {"Psion_SniperRifle_Normal": 1})
same("a name that says nothing", fights.crew("Cabal", "D刷怪-波2二层后"), None)
same("a race that we do not know", fights.crew("Taken", "军团3N"), None)

same("Shank has letters that look like ranks", crew("Fallen", "55重型Shank1E手枪3N"), {"HeavyShank_Turret_Elite": 1, "Dreg_Pistol_Normal": 3})
same("so many of them", crew("Cabal", "D-战兽*6"), {"WarBeast_Default_Normal": 6})
same("two kinds", crew("Cabal", "C-百夫长+方阵*2-1"), {"Centurion_BFG_Elite": 1, "Phalanx_SlugRifle_Normal": 2})
same("the Hive", crew("Hive", "45a女巫2N"), {"Wizard_Default_Elite": 2})

for quest, idx, boss in ((630001, 11, "Destination_Fallen_PrimeServitor_Default_MiniBoss_JHQ"), (630002, 11, "Destination_Hive_Ogre_Default_MiniBoss_JHQ"),
                         (630005, 12, "Destination_Fallen_Captain_MoltenWelder_MiniBoss_JHQ")):
    spawn = next(node["Param"]["entSpawn"] for node in quests.script(quest)["NodeData"].values() if node["Param"].get("idx") == idx)
    script = steps.level(spawn["name"])
    if script:
        same(f"{quest}: the boss comes out of its cage", [fights.caged(script, script[key]) for key in spawn["entity"]], [[boss]])

for quest in (10192, 20906):
    key, node = next((k, n) for k, n in quests.script(quest)["NodeData"].items() if (n.get("Param") or {}).get("idx") == 10)
    if not steps.level(node["Param"]["moveNpc"]["name"]):
        continue
    session = simfight.session()
    session.space_id = "test"
    session.guids[session.avatar_id] = 999
    session.call, session.entity_call, session.log = Mock(), Mock(), Mock()
    work = session.quests.work[quest] = steps.work(quest, node)(session.quests, quest, key, node)
    work.later, session.quests.finish = Mock(), Mock()
    work.begin()
    same(f"{quest}: goes to the monitor", work.walker.points[-1], steps.spot(node["Param"]))
    same(f"{quest}: visible without a fight", (work.walker.eid in session.ships, work.walker.eid in session.monsters), (True, False))
    if quest == 10192:
        same("the tank has its turrets", bool(session.parts_of(work.walker.eid)), True)
    for _ in range(1000):
        work.tick(work.walker.pos, 0.1)
    work.later.assert_called_once()
    work.later.call_args.args[1]()
    session.quests.finish.assert_called_once_with(quest, key)
    session.quests.clear(quest)
    same(f"{quest}: the actor and any turrets leave", (bool(session.ships), bool(session.parts)), (False, False))

seen = 0
for (quest, idx), (script, race, stages) in fights.FIGHTS.items():
    key, node = next((key, node) for key, node in quests.script(quest)["NodeData"].items() if (node.get("Param") or {}).get("idx") == idx)
    same(f"{quest}, {idx}: waits", node["Type"] in ("TaskWaitEtsSignal", "TaskEtsVarCheck", "TaskEntityAttrCheck"), True)
    if not steps.level(script) or (quest, idx) in holds.GUARDS:  # those are in test_holds.py
        continue
    seen += 1
    session = simfight.session()
    ids = []
    session.create_in_space = lambda *args, **kwargs: f"enemy{len(ids.append(1) or ids):011d}".encode()
    session.remove_entity = lambda eid: session.monsters.pop(eid, None)
    timers, over = [], []
    session.quests.finish = lambda number, step: over.append(step)
    session.quests.update = lambda number: work.custom()
    work = steps.work(quest, node)(session.quests, quest, key, node)
    work.later = lambda wait, what: timers.append(what)
    same(f"{quest}, {idx}: every wave has somebody", {stage for stage, _, _ in fights.groups(steps.level(script), stages)}, set(range(len(stages))))
    if (quest, idx) == (20401, 22):
        session.position = steps.spot(work.param)
    work.begin()
    if (quest, idx) == (630015, 4):
        same("three Cabal patrols by the bridge", work.total, 9)
        same("the patrols alone do not finish the step", work.enough(), False)
    if (quest, idx) == (20401, 22):
        same("the tunnel has seventeen Fallen", work.total, 17)
        same("the Heavy Shank and three Dregs wait for the entrance to clear",
             [len(kinds) for kinds, _, stage in work.to_come if stage == 1], [4])
        same("walking to the tunnel exit does not finish it", len(over), 0)
    waves, most, fought = [work.stage], 0, 0
    for _ in range(300):
        if over:
            break
        for eid in list(work.targets):  # some want something destroyed, too: that is looked at below
            work.hit(eid)
        for eid in list(getattr(work, "cores", ())):  # or somebody had a key (batteries.py)
            work.used(eid)
            work.used(work.machine)
        if (quest, idx) == (630015, 4) and not work.to_come and not work.here and not work.near():
            same("the cleared patrols still wait for the bridge", len(over), 0)
            session.position = steps.spot(work.param)
        most = max(most, len(work.here))
        for eid in work.here:  # all that are there are dead
            session.monsters[eid] = 0.0
            fought += 1
        timers.pop()()
        waves += [work.stage] if work.stage not in (waves[-1], None) else []
    same(f"{quest}, {idx}: it ends", len(over), 1)
    same(f"{quest}, {idx}: the waves come in turn", waves, list(range(len(stages))))
    same(f"{quest}, {idx}: all of them were there", fought, work.total)
    same(f"{quest}, {idx}: not too many at a time", most <= steps.AT_ONCE, True)
    session.enemies.groups.clear()
    again = steps.work(quest, node)(session.quests, quest, key, node)
    again.later = lambda wait, what: None
    again.begin()
    same(f"{quest}, {idx}: somebody is there", bool(session.enemies.groups), True)
    again.leave()
    same(f"{quest}, {idx}: nobody stays when he follows another quest", session.enemies.groups, [])
for quest, idx in fights.FIGHTS:  # nobody is in the fights of two steps
    mine = {key for _, key, _ in fights.groups(steps.level(fights.FIGHTS[quest, idx][0]), fights.FIGHTS[quest, idx][2])}
    for node in quests.script(quest)["NodeData"].values():
        other = node["Param"].get("idx")
        if other != idx:
            theirs = {key for _, key, _ in fights.groups(steps.level(fights.FIGHTS[quest, other][0]), fights.FIGHTS[quest, other][2])} \
                if (quest, other) in fights.FIGHTS else set()
            same(f"{quest}: nobody is in {idx} and in {other}", [fights.name(steps.level(fights.FIGHTS[quest, idx][0])[key]) for key in mine & (
                theirs | set((node["Param"].get("entSpawn") or {}).get("entity") or []))], [])
LOOK = {(20434, 305): "s5328", (20434, 402): "s5328", (20436, 404): "s5328", (20436, 503): "s5328", (20810, 43): "s4893", (210404, 24): "s5266",
        (20710, 13): "s4070", (20902, 11): "s5179", (20902, 14): "s5179", (20902, 17): "s5179"}
# (while it is whole, when it is broken): the state and the effect that belongs to it, for those that have one in the level script
EFFECTS = {(10232, 30): ((0, "e32159"), None), (20106, 33): ((2, "e30435"), (3, "e30412")), (20405, 6): ((0, "e30911"), (3, "e30912"))}
for (quest, idx), (script, right, wrong) in fights.TARGETS.items():
    key, node = next((key, node) for key, node in quests.script(quest)["NodeData"].items() if (node.get("Param") or {}).get("idx") == idx)
    same(f"{quest}, {idx}: waits for them", node["Type"] in ("TaskWaitEtsSignal", "TaskEtsVarCheck", "TaskEntityAttrCheck"), True)
    if not steps.level(script):
        continue
    session = simfight.session()
    session.create_in_space = lambda *args, **kwargs: f"thing{len(made.append(args) or made):011d}".encode()
    gone = set()
    session.remove_entity = gone.add
    made, timers, over = [], [], []
    session.quests.finish = lambda number, step: over.append(step)
    session.quests.update = lambda number: None
    work = session.quests.work[quest] = steps.work(quest, node)(session.quests, quest, key, node)
    work.later = lambda wait, what: timers.append(what)
    work.begin()
    many = len(work.targets)
    if quest == 630012:
        same(f"generator {idx}: slag at a support soldier", work.ball is not None, True)
        same(f"generator {idx}: only the active generator", list(work.ball.spots), list(work.targets))
    if quest == 20710:
        same("Rossi: the one device in the last fight", (idx, many), (13, 1))
        same("Rossi: it also waits for enemies", work.total > 0, True)
    same(f"{quest}, {idx}: there is something", many > 0, True)
    shown = [args[1] for args in made if args[0] == "Destructible"]
    same(f"{quest}, {idx}: each has a model that the client knows", all(one.get("charid") in combat.table("BaseModel") for one in shown), True)
    same(f"{quest}, {idx}: the right one", {one["charid"] for one in shown}, {LOOK.get((quest, idx), fights.NOTHING)})
    whole, broken = EFFECTS.get((quest, idx), ((2, None), None))
    for one in shown:
        plays = {show["logicStateID"]: show["effectID"] for show in one.get("Status_stateToLogicList", ())}
        same(f"{quest}, {idx}: its effect belongs to its state", (one["Status_state"], plays.get(one["Status_state"])), whole)
        if broken:
            same(f"{quest}, {idx}: and another one to when it is broken", plays.get(fights.BROKEN), broken[1])
    same(f"{quest}, {idx}: other shots do nothing", session.quests.hit(b"somebody else"), False)
    if wrong:
        broken, before = next(iter(work.targets)), {*work.targets, *work.wrong}
        session.quests.hit(broken)
        same(f"{quest}, {idx}: one is left out", len(work.targets), many - 1)
        session.quests.hit(next(iter(work.wrong)))
        same(f"{quest}, {idx}: the old ones go, the broken one, too", gone, before)
        same(f"{quest}, {idx}: the wrong one brings them back", len(work.targets), many)
    for _ in range(100):  # the enemies first
        if not work.here and not work.to_come:
            break
        session.monsters.update(dict.fromkeys(work.here, 0.0))
        timers.pop()()
    timers.pop()()
    same(f"{quest}, {idx}: it waits for the last of them", len(over), 0)
    for eid in list(work.targets):
        session.quests.hit(eid)
    if wrong:  # in the second before the end
        timers.pop()()
        session.quests.hit(next(iter(work.wrong)))
        timers.pop()()
        same(f"{quest}, {idx}: a wrong shot at the last moment counts", (len(over), len(work.targets)), (0, many))
        for eid in list(work.targets):
            session.quests.hit(eid)
    for _ in range(3):  # the gate of 10211 takes one more: it dissolves first
        if not over:
            timers.pop()()
    same(f"{quest}, {idx}: it ends", len(over), 1)
print(seen, "of", len(fights.FIGHTS), "fights looked at")
simfight.done()
