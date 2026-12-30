"""Every step of every mission begins without an error (courses.Acts.begin), without the game: python -I tools/test_steps.py [TABLES]
It needs runtime/levels, too. A step that fails there leaves the player waiting: the plate in the Abyss did, and no other test had begun it."""
import asyncio
import os
import sys
import types
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import combat  # noqa: E402
import missions  # noqa: E402

SILENT = "set_props", "set_attr", "entity_call", "start_node", "end_node", "say", "hush", "list_append", "list_pop", "remove_entity", "later", "log"


def player(dungeon):
    session = simfight.session()
    session.dungeon = session.mission = dungeon
    session.position = 0.0, 0.0, 0.0

    def create(*what, **more):
        eid = f"e{len(session.guids)}".encode()
        session.guids[eid] = 0
        return eid
    session.create_in_space = session.create_character = create
    for name in SILENT:
        setattr(session, name, lambda *what, **more: None)
    return session


async def main():
    courses = {dungeon: plan for dungeon in map(int, combat.table("DungeonData")) if (plan := missions.plan(dungeon))}
    if not courses:
        sys.exit("No level scripts in runtime/levels: tools/gamedata.py makes them.")
    for dungeon, plan in courses.items():
        session, failed = player(dungeon), []
        for number, step in enumerate(plan):
            session.step = number
            session.fight = []
            if "oversoul" in step:  # the session has the boss before the step begins (Prologue.next_step)
                session.fight, boss = [b"boss"], types.SimpleNamespace(prefab_id=step["enemies"][0][0])
                session.enemies.find = lambda eid, boss=boss: boss
                session.monsters[b"boss"] = session.full[b"boss"] = 1.0
            try:
                session.acts.begin(step)
            except Exception as error:
                failed.append(f"step {number}: {error!r}")
        simfight.check(f"{dungeon}: {len(plan)} steps begin {'; '.join(failed[:3])}", float(len(failed)), 0.0)

    print(f"{sum(map(len, courses.values()))} steps in {len(courses)} missions")  # fewer than before: some are not looked at any more


asyncio.run(main())
simfight.done()
