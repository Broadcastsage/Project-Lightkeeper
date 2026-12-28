"""The exploration of the destinations (docs/exploration.md). Area quests and their progress rewards."""
import collections
import functools

import combat
import gate

INTERACT = 99  # InteractData: generic Interact prompt, as in codes.py
RECORD = "Destination_exploreRecord"

PLACES = "DestTreasureBoxData", "DestViewPointData", "DestGamePlayData", "DestInteractExplorationData"  # chests, sights, puzzles, who gives quests


def scripts():
    """The level scripts of everything that counts, for DRGATE_LEVELS (enemies.py)."""
    names = (row.get("etsName") for name in PLACES for row in combat.table(f"Ets2Data/{name}").values() if row.get("explorationID"))
    return sorted({name for name in names if isinstance(name, str) and name.strip()})


@functools.lru_cache(None)
def offers():
    """The tasks of the InteractExplorationEntity markers, keyed by quest."""
    return {row["taskID"]: row for row in combat.table("Ets2Data/DestInteractExplorationData").values() if row.get("taskID") and row.get("explorationID")}


def records(avatar):
    """Use completed tasks as the sole source of credit, including on older saves."""
    counts = collections.Counter(row["explorationID"] for quest, row in offers().items() if str(quest) in avatar.get("questsDone", {}))
    if not counts:
        return {}
    entries = combat.table("ExplorationEntryData")
    types = combat.table("ExplorationEntryTypeData")
    result = {}
    for key, count in counts.items():
        entry = entries.get(str(key))
        if not entry or str(entry["typeID"]) not in types:
            continue
        area = entry["bubbleID"]
        claimed = avatar.get("areaRewards", {}).get(str(area), [])
        record = result.setdefault(area, {"finishedEntries": {}, "value": 0, "rewardRecord": list(claimed)})
        count = min(count, entry["totalNum"])
        record["finishedEntries"][key] = count
        record["value"] += count * types[str(entry["typeID"])]["exploreValue"]
    return result


def finished(session, quest):
    row = offers().get(quest)
    if row and (record := records(session.avatar).get(row["bubbleID"])):
        session.set_attr(session.avatar_id, [RECORD, row["bubbleID"]], record)


def claim(session, area, points):
    """Destination.ReceiveExplorationStageReward sends the area and threshold. Resolve the reward locally."""
    import rewards
    if type(area) is not int or type(points) is not int:
        return
    record = records(session.avatar).get(area)
    if not record or points > record["value"] or points in record["rewardRecord"]:
        return
    cfg = combat.table("BubbleExplorationData").get(str(area), {})
    reward = next((row["reward"] for row in cfg.get("levelCfg", []) if row["value"] == points), None)
    if not reward or not rewards.entry("RewardDetail", reward):
        return
    with gate.DB.whole():
        if reward not in session.rewards.give(reward):
            return
        record["rewardRecord"].append(points)
        session.avatar.setdefault("areaRewards", {})[str(area)] = record["rewardRecord"]
        gate.DB.save()
    session.set_attr(session.avatar_id, [RECORD, area], record)


def arrive(session):
    """Offer unclaimed quests at their level-script markers in the open world."""
    import missions
    import quests
    import steps
    session.area_tasks = {}
    if session.dungeon:
        return
    space = combat.table("SpaceData").get(str(session.spaceno), {})
    dest = space.get("destID")
    if not dest or not space.get("isDestination"):
        return
    tasks = combat.table("TaskData")
    for quest, row in offers().items():
        script = row["etsName"]
        if row["destID"] != dest or script not in session.scripts:
            continue
        if str(quest) in session.quests.active() or str(quest) in session.quests.finished():
            continue
        task = tasks.get(str(quest), {})
        if not task.get("Formal") or not quests.script(quest) or not session.quests.ready(quest, task):
            continue
        if not session.quests.ready(quest, quests.script(quest)["TaskData"]):
            continue
        things = steps.level(script)
        key = row["onlyKey"].removeprefix(script + "_")
        if things.get(key, {}).get("Type") != "InteractExplorationEntity":
            continue
        thing = things[key]
        own = thing["Property"]
        eid = session.create_in_space(thing["Type"], {
            **missions.ids({**things, key: {**thing, "script": script}}, key),
            "charid": own["charid"], "taskID": quest, "explorationID": row["explorationID"],
            "showEnterPhaseEffect": own.get("showEnterPhaseEffect", False),
            "Interact_cfgs": [gate.interact_cfg(INTERACT, "")]}, row["position"])
        session.area_tasks[eid] = quest


def use(session, eid, choice):
    if choice != INTERACT:
        return
    quest = getattr(session, "area_tasks", {}).pop(eid, None)
    if quest:
        session.remove_entity(eid)
        if str(quest) not in session.quests.active() and str(quest) not in session.quests.finished():
            session.quests.accept(quest)
