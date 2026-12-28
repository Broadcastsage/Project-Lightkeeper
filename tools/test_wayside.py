"""Enemies along the way of a quest (server/wayside.py): python -I tools/test_wayside.py [TABLES]
It needs runtime/levels, too. A level script that is missing is passed over."""
import math
import os
import sys
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import enemies  # noqa: E402
import fights  # noqa: E402
import quests  # noqa: E402
import steps  # noqa: E402
import wayside  # noqa: E402


def same(name, got, want):
    if got != want:
        print(f"  {name}: {got!r}, not {want!r}")
    simfight.check(name, float(got == want), 1.0)


def player(there):
    """A session whose player follows the quest `there`."""
    session = simfight.session()
    session.create_in_space = lambda *args, **kwargs: f"enemy{len(session.guids):011d}".encode()
    session.remove_entity = lambda eid: session.monsters.pop(eid, None)
    session.quests.here, session.quests.away, session.quests.loading = lambda: there, lambda: False, lambda: False
    session.enemies.groups.clear()
    return session, wayside.Wayside(session)


seen, taken = 0, {}
for where, (script, race, names) in wayside.WAYS.items():
    quest, idx = where
    nodes = quests.script(quest)["NodeData"]
    keys = [key for key, node in nodes.items() if node["Param"].get("idx") == idx]
    same(f"{quest}, {idx}: there is such a step", len(keys), 1)
    level = steps.level(script)
    if not level:
        continue
    seen += 1
    found = wayside.groups(where)
    same(f"{quest}, {idx}: every group has somebody", len(found) == len(fights.groups(level, [names])) > 0, True)
    same(f"{quest}, {idx}: the client knows all of them", all(fights.known(prefab) for _, prefabs, _ in found for prefab in prefabs), True)
    for key, _, _ in found:
        same(f"{quest}, {idx}: {fights.name(level[key])} is only there once", taken.setdefault((quest, key), where), where)
    # nobody who belongs to a fight of the quest
    used = {key for node in nodes.values() for key in (node["Param"].get("entSpawn") or {}).get("entity") or []}
    used |= {key for (whose, _), (name, _, stages) in fights.FIGHTS.items() if whose == quest for _, key, _ in fights.groups(steps.level(name), stages)}
    same(f"{quest}, {idx}: nobody who comes in a fight", used & {key for key, _, _ in found}, set())

    session, way = player(place := quests.places(quest).get(keys[0]) or 1003)
    session.position = [found[0][2][0] + 1000.0, 0.0, 0.0]
    way.begin(quest, [], idx, {idx: place})
    way.tick(quests.region)
    same(f"{quest}, {idx}: nobody while he is far away", way.crowds, [])
    session.position = list(found[0][2])
    session.quests.loading = lambda: True
    way.tick(quests.region)
    same(f"{quest}, {idx}: nobody while the client loads the place", way.crowds, [])
    session.quests.loading = lambda: False
    way.tick(quests.region)
    alive = [enemy for _, group in way.crowds for enemy in group.members]
    same(f"{quest}, {idx}: they are there when he comes", 0 < len(alive) <= max(wayside.MOST, len(found[0][1])), True)
    for _ in range(40):
        session.monsters.update({enemy.eid: 0.0 for _, group in way.crowds for enemy in group.members})
        session.enemies.groups.clear()  # Enemies.tick does that when all of a group are dead
        left = way.at[quest][2]
        if left:
            session.position = list(left[0][2])
        way.tick(quests.region)
    same(f"{quest}, {idx}: each comes once", (way.at[quest][2], way.crowds), ([], []))

where = next((where for where in wayside.WAYS if where[0] == 20704 and steps.level(wayside.WAYS[where][0])), None)
if where:
    first = wayside.groups(where)[0][2]
    session, way = player(1003)
    session.position = list(first)
    way.begin(where[0], [], where[1], {where[1]: 1002})
    way.tick(quests.region)
    same("not on another map", way.crowds, [])
    way.leave(where[0])
    way.begin(where[0], [where[1]], 999, {where[1]: 1003})
    way.tick(quests.region)
    same("also after a login a step later", bool(way.crowds), True)
    session.position = [first[0] + enemies.FAR + 50, first[1], first[2]]
    way.over(where[0])
    way.tick(quests.region)
    same("gone when he is far away", (way.crowds, session.enemies.groups), ([], []))
    session.position = list(first)
    way.begin(where[0], [], where[1], {where[1]: 1003})
    way.tick(quests.region)
    way.leave(where[0])
    same("gone when he follows another quest", (way.crowds, session.enemies.groups, way.at), ([], [], {}))
same("the last entry that has begun", wayside.entry(20704, [15, 21], 16), (20704, 16))
same("still the one before", wayside.entry(20704, [15], 21), (20704, 15))
same("another quest", wayside.entry(1, [15], 16), None)
print(seen, "of", len(wayside.WAYS), "entries looked at")
simfight.done()
