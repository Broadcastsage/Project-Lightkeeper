"""Somebody takes the things that the player brings him in a quest (TaskDeliverItems). Run with python -I tools/test_hand_in.py. Needs the
tables of tools/gamedata.py."""
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402  (finds the server)
import combat  # noqa: E402
import quests  # noqa: E402
import steps  # noqa: E402

# Released quests with such a step. 101...: the main story
RELEASED = [10166, 10174, 10176, 10192, 10202, 20301, 20305, 20306, 20502]


def check(what, found, wanted):
    simfight.check(f"{what}: {found}", float(found == wanted), 1)


session = simfight.session()
session.rewards.props({"Backpack_weaponData": {}, "Role_roleData": {}})
theirs, finished = session.quests, []
theirs.there = lambda quest: True
theirs.finish = lambda quest, node: finished.append(quest)
steps_there = [(int(number), key, node) for number, data in combat.table("TaskData").items() if number.isdigit() and data.get("Formal") == 1
               and quests.script(int(number)) for key, node in quests.script(int(number))["NodeData"].items() if node["Type"] == "TaskDeliverItems"]
check("the quests with such a step", sorted(quest for quest, _, _ in steps_there), RELEASED)
unusable, ignored, taken, kept = [], [], [], []
for quest, node_id, node in steps_there:
    somebody = quests.people_in(node["Param"])[0]
    items = {str(item["id"]): item["num"] for item in node["Param"]["fixedID2Num"]}
    for always_there in (True, False):
        for owned in (items, {}):  # not every quest gives the player what he is to bring
            finished.clear()
            session.avatar["items"] = dict(owned)
            session.avatar.setdefault("quests", {})[str(quest)] = {"node": node_id, "done": []}
            theirs.standing, theirs.people = ({b"npc": somebody}, {}) if always_there else ({}, {b"npc": somebody})
            theirs.work = {quest: steps.work(quest, node)(theirs, quest, node_id, node)}
            theirs.work[quest].begin()
            offered = [choice for choice in theirs.choices(b"npc") if choice["taskID"] == quest]
            # TASK_INTERACT: the client takes the time from "dur" of the step (InteractPlayerComponent._RefreshInteractUI)
            if len(offered) != 1 or offered[0]["uiType"] == steps.TASK_INTERACT and "dur" not in node["Param"]:
                unusable.append((quest, always_there))
                continue
            theirs.use(b"npc", 4040)
            if finished:
                taken.append(quest)
            theirs.use(b"npc", offered[0].get("interactID"))
            if finished != [quest]:
                ignored.append((quest, always_there))
            if any(session.avatar["items"].get(item) for item in items):
                kept.append(quest)
            del session.avatar["quests"][str(quest)]
check("steps without a button that works", unusable, [])
check("steps where the press does nothing", ignored, [])
check("steps that end with another choice of the same character", taken, [])
check("steps after which the player still has the things", kept, [])
simfight.done()
