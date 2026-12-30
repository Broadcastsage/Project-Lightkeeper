"""Quests that nothing in the data gives to the player (quests.GIVEN): python -I tools/test_given_quests.py

Needs your own runtime/tables, see simfight.py."""
import os
import sys
sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: dis.py here is not the one of Python
import simfight  # noqa: E402
import quests  # noqa: E402


def comes(quest, *done, role="h312", met=None):
    session = simfight.session(role)
    session.avatar["questsDone"] = {str(one): 1 for one in done}
    session.relics.levels = {role: {}}
    if met is not None:
        session.conditions.unlocked = lambda condition: met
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
check("Radegast's call not at the beginning", comes(10302), False)
check("not without its condition", comes(10302, 10301, met=False), False)
check("after 10301", comes(10302, 10301, met=True), True)
check("only once", comes(10302, 10301, 10302, met=True), False)
check("not before 10301 is over", comes(10302, met=True), False)
check("those of events that are over do not come", any(comes(quest, 10191, 10301, met=True) for quest in (20309, 20310)), False)
check("it has a script", bool(quests.script(20820)), True)
simfight.done()
