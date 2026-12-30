"""Quests that nothing in the data gives to the player (quests.GIVEN): python -I tools/test_given_quests.py

Needs your own runtime/tables, see simfight.py."""
import os
import sys
sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: dis.py here is not the one of Python
import simfight  # noqa: E402
import quests  # noqa: E402


def comes(quest, *done, role="h312"):
    session = simfight.session(role)
    session.avatar["questsDone"] = {str(one): 1 for one in done}
    session.relics.levels = {role: {}}
    return quest in session.quests.due()


def check(name, got, want):
    simfight.check(name, float(got), float(want))


check("not at the beginning", comes(20820), False)
check("after 10191", comes(20820, 10191), True)
check("only for who has Efrideet", comes(20820, 10191, role="h104"), False)
check("only once", comes(20820, 10191, 20820), False)
for quest in range(20821, 20828):
    check(f"{quest} follows by itself", comes(quest, 10191, quest - 1), True)
    check(f"{quest} not before", comes(quest, 10191), False)
check("those without a place still do not come", any(comes(quest, 10191) for quest in (10302, 20309, 20310)), False)
check("it has a script", bool(quests.script(20820)), True)
simfight.done()
