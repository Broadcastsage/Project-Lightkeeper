"""The mission of the side quest 20305 (server/library.py). Run with python -I tools/test_library.py. Needs the tables and levels of tools/gamedata.py."""
import collections
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402  (finds the server)
import combat  # noqa: E402
import library  # noqa: E402
import missions  # noqa: E402
import quests  # noqa: E402

QUEST = 20305


def check(what, found, wanted):
    simfight.check(f"{what}: {found}", float(found == wanted), 1)


story, script = missions.plan(library.MISSION), missions.script(library.MISSION)
if not story:
    print("the level script SQ-Oldcity-M1 is missing: nothing tested")
    sys.exit(0)

groups = [step.get("enemies", []) + [enemy for _, wave in step.get("waves", ()) for enemy in wave] for step in story]
there = collections.Counter(enemy[0] for group in groups for enemy in group)
check("he falls back twice", there[library.BOSS], 3)
there[library.BOSS] = 1
check("as many enemies as the client's table says", dict(there), combat.table("DungeonMonstersData")[str(library.MISSION)]["monsters"])
fights = [step for step in story if step.get("enemies", [[None]])[0][0] == library.BOSS]
check("he goes on with what he had left", [(step.get("starts"), step.get("until")) for step in fights], [(None, 2 / 3), (2 / 3, 1 / 3), (1 / 3, None)])
check("every step has a place to come back to", [number for number, step in enumerate(story) if "back" not in step], [])
used = [key for step in story if "gathers" in step for key in step["gathers"][1]]
check("things to use", len(used), 5)
check("their looks", [missions.shown(script[key]).get("Status_state", 0) for key in used], [0, 1 << 20, 1 << 20, 1 << 20, 1 << 21])

session = simfight.session()
own, went = session.quests, []
own.go = lambda place, *spot: went.append(place)
session.later = lambda *what: None
session.space_id, session.filled = "a mission", "another place"  # still on the way: the client gets nothing
wait = next(key for key, node in quests.script(QUEST)["NodeData"].items() if node["Type"] == "TaskWaitEtsSignal")
own.active()[str(QUEST)], session.avatar["topTask"] = {"node": wait, "done": []}, QUEST
check("where it waits", own.place(QUEST), library.MISSION)
own.won(601301)
check("another mission is not its signal", own.active()[str(QUEST)]["node"], wait)
own.over = False
own.follow(QUEST)
check("who has left it gets back in", went.pop(), library.MISSION)
own.won(library.MISSION)
check("the end of the mission is", own.active()[str(QUEST)]["node"] != wait, True)
check("and it brings the player back to Haven", went, [100101])
others = [quest for quest in map(int, filter(str.isdigit, combat.table("TaskData"))) if quest != QUEST and quests.script(quest) and any(
    quests.signal_of(node, quests.places(quest).get(key)) for key, node in quests.script(quest)["NodeData"].items())]
check("no other quest has such a step", others, [])
simfight.done()
