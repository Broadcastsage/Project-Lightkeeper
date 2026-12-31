"""The things that one uses in a quest look as the level script says. Run with python -I tools/test_quest_things.py. Needs the tables and levels of tools/gamedata.py."""
import collections
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402  (finds the server)
import combat  # noqa: E402
import quests  # noqa: E402
import steps  # noqa: E402

READY = 1 << 20  # InteractEntityState: it can be used
# (quest, idx of the step) -> the state for which the level script has a look, as compared in the game
SEEN = {(202460, 2): READY, (202320, 5): READY, (10232, 43): READY, (10182, 11): READY}


def check(what, found, wanted):
    simfight.check(f"{what}: {found}", float(found == wanted), 1)


def used(quest):
    """(idx of the step, level script, key, entry of the tables) of everything that somebody uses in a quest."""
    for node in quests.script(quest)["NodeData"].values():
        param = node.get("Param") or {}
        places = [param.get("target")] if node["Type"] == "TaskInteract" else []
        for place in places + [added["target"] for added in param.get("autoAddInteract_cfgs") or []]:
            for key, thing in steps.things(place).items():
                if thing["entityType"] not in steps.PEOPLE:
                    yield param.get("idx"), place["name"], key, thing


session, made = simfight.session(), []
session.create_in_space = lambda kind, props, place: made.append((kind, props)) or b"thing"
found, kinds, wrong, there = {}, collections.Counter(), [], 0
for quest in sorted(int(number) for number in combat.table("TaskData") if number.isdigit() and quests.script(int(number))):
    for idx, script, key, thing in used(quest):
        made.clear()
        session.quests.make(quest, script, key, thing, (steps.INTERACT, ""))
        kind, props = made[0]
        entry = steps.level(script).get(key)
        there += bool(entry)
        looks = {look["Property"]["logicStateID"] for look in ((entry or {}).get("Status") or {}).get("stateToLogicList") or ()}
        if looks and props.get("Status_state", 0) not in looks or not looks and "Status_state" in props:
            wrong.append((quest, idx))
        if "Status_state" in props:
            found[quest, idx] = props["Status_state"]
            kinds[kind] += 1
if not there:
    sys.exit("no levels (tools/gamedata.py)")
check("everything with a look has a state that shows it, and nothing else has a state", wrong, [])
check("the ones that were compared in the game", {step: found.get(step) for step in SEEN}, SEEN)
check("only things for which the client knows such states", set(kinds) <= {"InteractEntity", "InteractWeaponEntity"}, True)
print(len(found), "steps with such a state:", found)
simfight.done()
