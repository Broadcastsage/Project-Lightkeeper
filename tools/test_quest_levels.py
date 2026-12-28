"""Which level scripts the quests name (server/quests.py), for DRGATE_LEVELS: python -I tools/test_quest_levels.py [TABLES]"""
import os
import sys
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import combat  # noqa: E402
import quests  # noqa: E402


def check(name, got, want):
    simfight.check(name, float(got), float(want))


steps = {"a": {"Param": {"bb_ets": "Course", "nodeTitle": "text", "name": "nobody", "ets_switch": [{"entity": ["key"], "name": "Switch", "nodeKeys": []}],
                         "ets_spacenos": [{"ets_list": [{"ets": "Place", "delay_time": 3}], "spaceno": 1002}], "target": {"entity": [], "name": ""}}},
         "b": {"Param": None}}
real, table = quests.script, combat.table
quests.script = lambda quest: {"1": {"NodeData": steps}, "2": {"NodeData": {"c": {"Param": {"bb_ets": "Unreleased"}}}}}.get(quest)
combat.table = lambda name: {"1": {"Formal": 1}, "2": {"Formal": 0}, "3": {"Formal": 1}, "_reload_all": True}
check("those of the released quests, each once", quests.scripts() == ["Course", "Place", "Switch"], True)
quests.script, combat.table = real, table
if quests.script(10001):
    check("the quests of the game name some", len(quests.scripts()) > 100, True)
simfight.done()
