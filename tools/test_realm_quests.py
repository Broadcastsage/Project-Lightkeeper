"""Quests that want a run in the Realm of the Nine or of Morgran's Prey (server/quests.py): python -I tools/test_realm_quests.py [TABLES]
It needs runtime/levels, too."""
import os
import sys
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import prey  # noqa: E402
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


def progression():
    """Drive the quest graph with simulated client completions for non-mission steps."""
    session = simfight.session()
    book = session.quests
    book.finished()["10163"] = 1
    book.look = book.show_people = lambda: None
    book.loading = lambda: True  # suppress client UI while stepping through the graph
    session.handbook.check = lambda: None
    rewards = []
    session.rewards.give = lambda *args: rewards.append(args)
    launched = []
    session.strikes.match = launched.append
    check("no extra quests before Order", bool(set(book.due()).intersection(quests.UNRELEASED)), False)
    for quest, tower in ((10164, ORDER), (20207, CHAOS), (20211, EXPANSE)):
        if quest == 20207:
            session.avatar["teamLevel"] = 39
            check("Chaos after Order", 20207 in book.due(), True)
            check("Expanse waits for level 40", 20211 in book.due(), False)
            session.avatar["teamLevel"] = 40
        check(f"{quest} offered", quest in book.due(), True)
        rewards.clear()
        book.accept(quest)
        check(f"{quest} already active", quest in book.due(), False)
        played = False
        for _ in range(80):
            if str(quest) in book.finished():
                break
            node = book.node(quest)
            current = book.active()[str(quest)]["node"]
            if node["Type"] == "TaskGamePlaySuccess":
                check(f"{quest} playable", book.playable(node["Param"]), True)
                if quest != 10164:
                    book.follow(quest)
                    check(f"{quest} launches an open tower", launched.pop(), tower)
                book.won_strike(CHAOS if tower == ORDER else ORDER)
                check(f"{quest} ignores other modes", book.active()[str(quest)]["node"] == current, True)
                book.won_strike(tower)
                played = True
            else:
                book.finish(quest, current)
        if quest != 10164:
            check(f"{quest} no extra reward", len(rewards), 0)
        check(f"{quest} played", played, True)
        check(f"{quest} complete", str(quest) in book.finished(), True)
        check(f"{quest} not repeated", quest in book.due(), False)


progression()


# 10165 has a group of three runs of Morgran's Prey, and one of them is enough
RUN, HARDER = 3000201, 3000102
if not prey.dungeon(RUN):
    sys.exit("No level scripts of Morgran's Prey in runtime/levels: tools/gamedata.py makes them.")
nodes = quests.script(10165)["NodeData"]
key = next(key for key, node in nodes.items() if node["Type"] == "TaskGroup")


def group():
    session = waits(10165)
    session.quests.active()["10165"] = {"node": key, "done": []}
    return session


session = group()
check("three runs", sum(quest == 10165 for quest, _ in session.quests.missions()), 3)
work = steps.KINDS["TaskGroup"](session.quests, 10165, key, nodes[key])
work.later = lambda *args: session.done.append("passed over")
work.begin()
check("the group is not passed over", len(session.done), 0)
for run, want in ((RUN, 1), (HARDER, bool(prey.dungeon(HARDER))), (ORDER, 0)):
    session = group()
    session.quests.won_strike(run)
    check(f"10165 after {run}", len(session.done), want)
session = group()  # the next step must not end with the same run
session.quests.finish = lambda quest, node: (session.done.append(quest), session.quests.active()["10165"].update(node=nodes[key]["Output"]["__out__"][0]))
session.quests.won_strike(RUN)
check("one run is one step", len(session.done), 1)
session = group()
session.quests.active()["10164"] = {"node": step(10164), "done": []}
session.quests.won_strike(RUN)
check("and the quest of the Nine does not count it", session.done == [10165], True)
simfight.done()
