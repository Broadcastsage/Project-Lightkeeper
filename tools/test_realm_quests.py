"""Quests that want a run in the Realm of the Nine (server/quests.py, server/nine.py): python -I tools/test_realm_quests.py [TABLES]
It needs runtime/levels, too."""
import os
import sys
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import quests  # noqa: E402
import steps  # noqa: E402

ORDER, ANOTHER, CHAOS, EXPANSE = 2000107, 2000110, 2000301, 2000501


def step(quest):
    return next(key for key, node in quests.script(quest)["NodeData"].items() if node["Type"] == "TaskGamePlaySuccess")


def waits(quest=10164):
    """Somebody whose quest is at its run. What it goes on with is written down instead of done."""
    session = simfight.session()
    session.quests.active()[str(quest)] = {"node": step(quest), "done": []}
    done = session.done = []
    session.quests.finish = lambda number, node: done.append(number)
    return session


def check(name, got, want):
    simfight.check(name, float(got), float(want))


if not waits().nine.known(ORDER):
    sys.exit("No level scripts of the Realm of the Nine in runtime/levels: tools/gamedata.py makes them.")
node = quests.script(10164)["NodeData"][step(10164)]
param = node["Param"]
check("the quest names the first tower", quests.activity(param), ORDER)
session = waits()
check("the server has it", session.quests.playable(param), True)
mission = steps.Mission(session.quests, 10164, step(10164), node)
mission.later = lambda *args: session.done.append("passed over")
mission.begin()
check("it is not passed over", len(session.done), 0)
session.nine.known = lambda gameplay: False
mission.begin()
check("without the level scripts it is", len(session.done), 1)
for tower, want in ((ORDER, 1), (ANOTHER, 1), (CHAOS, 0), (EXPANSE, 0)):
    session = waits()
    session.quests.won_strike(tower)
    check(f"10164 after {tower}", len(session.done), want)
# the same from the hall behind the boss
session = waits()
session.create_in_space = lambda *args, **kwargs: b"E" * 16
session.enter_dungeon = lambda *args, **kwargs: None
session.strikes.result = lambda *args: {}
session.nine.begin(ORDER)
session.dungeon = session.nine.room
session.nine.arrive()
check("nothing yet in the first room", len(session.done), 0)
session.nine.go(len(session.nine.rooms) + 1)
session.dungeon = session.nine.room
session.nine.arrive()
check("won in the hall", len(session.done), 1)
check("where the next step waits for him", session.nine.room, 500203)
simfight.done()
