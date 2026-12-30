"""The exploration of the destinations (docs/exploration.md). Area quests and their progress rewards."""
import collections
import functools

import combat
import gate

INTERACT = 99  # InteractData: generic Interact prompt, as in codes.py
OPEN = 61  # InteractData, as for a small Front Lines chest
RECORD, FOG = "Destination_exploreRecord", "Destination_destFogFlag"

PLACES = "DestTreasureBoxData", "DestViewPointData", "DestGamePlayData", "DestInteractExplorationData"  # chests, sights, puzzles, who gives quests


def scripts():
    """The level scripts of everything that counts, for DRGATE_LEVELS (enemies.py)."""
    names = (row.get("etsName") for name in PLACES for row in combat.table(f"Ets2Data/{name}").values() if row.get("explorationID"))
    return sorted({name for name in names if isinstance(name, str) and name.strip()})


@functools.lru_cache(None)
def offers():
    """The tasks of the InteractExplorationEntity markers, keyed by quest."""
    return {row["taskID"]: row for row in combat.table("Ets2Data/DestInteractExplorationData").values() if row.get("taskID") and row.get("explorationID")}


@functools.lru_cache(None)
def sights():
    """The photo calls identify a sight by viewPointID, not the entity id."""
    return {row["viewPointID"]: row for row in combat.table("Ets2Data/DestViewPointData").values() if row.get("explorationID")}


@functools.lru_cache(None)
def chests():
    """One-time finds. Never offer a puzzle's reward chest as a separate find."""
    prizes = {row.get("boxOnlyKey") for row in combat.table("Ets2Data/DestGamePlayData").values()}
    return {row["treasureID"]: row for row in combat.table("Ets2Data/DestTreasureBoxData").values()
            if row.get("recordType") == 5 and row.get("recordFirst") and not row.get("randomRefresh")
            and row.get("explorationID") and row.get("treasureID") and row.get("onlyKey") not in prizes
            and row.get("onlyKey") == f"{row.get('etsName')}_{row.get('treasureKey')}"}


def records(avatar):
    """Count completed quests, distinct pictures and opened chests, including on older saves."""
    counts = collections.Counter(row["explorationID"] for quest, row in offers().items() if str(quest) in avatar.get("questsDone", {}))
    counts.update(sights()[number]["explorationID"] for number in set(avatar.get("sights", [])) if number in sights())
    counts.update(chests()[number]["explorationID"] for number in set(avatar.get("areaChests", [])) if number in chests())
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
        if not any(session.rewards.give(reward).get(reward, {}).values()):
            return
        record["rewardRecord"].append(points)
        session.avatar.setdefault("areaRewards", {})[str(area)] = record["rewardRecord"]
        gate.DB.save()
    session.set_attr(session.avatar_id, [RECORD, area], record)


def leave(session):
    """Stop accepting callbacks from the previous space as soon as a transfer begins."""
    session.area_tasks, session.photo_spots, session.taking_photo, session.area_chests = {}, {}, None, {}


def lift_fog(session, place):
    """He has seen New Region Unlocked on the map of this destination, or how the fog of a part of it goes (RadarMapComponent.
    MarkDestinationFogOpend). Without the mark the map shows it each time that he opens it."""
    seen = session.avatar.setdefault("mapsSeen", [])
    if isinstance(place, int) and place not in seen:
        seen.append(place)
        gate.DB.save()
        session.list_append(session.avatar_id, FOG, place)


def arrive(session):
    """Offer unclaimed quests at their level-script markers in the open world."""
    import quests
    leave(session)
    if not getattr(session, "sights_sent", False):
        for number in session.avatar.get("sights", []):
            sync_photo(session, number)
        session.set_props(session.avatar_id, {FOG: list(session.avatar.get("mapsSeen", []))})
        session.sights_sent = True
    if session.dungeon:
        return
    space = combat.table("SpaceData").get(str(session.spaceno), {})
    dest = space.get("destID")
    if not dest or not space.get("isDestination"):
        return
    import strikes
    for number, row in chests().items():
        if row["destID"] != dest or row["etsName"] not in session.scripts or number in session.avatar.get("areaChests", []):
            continue
        eid = create(session, row, "SceneTreasureBox", treasureID=number, Status_state=strikes.CLOSED,
                     BornStatus_bornState=2, **strikes.usable(OPEN, 0, None))
        if eid:
            session.area_chests[eid] = number
    tasks = combat.table("TaskData")
    for number, row in sights().items():
        if row["destID"] != dest or row["etsName"] not in session.scripts or number in session.avatar.get("sights", []):
            continue
        marker = create(session, row, "DestinationViewPoint", viewPointID=number)
        if marker:
            session.photo_spots[number] = marker
    for quest, row in offers().items():
        if row["destID"] != dest or row["etsName"] not in session.scripts:
            continue
        if str(quest) in session.quests.active() or str(quest) in session.quests.finished():
            continue
        task = tasks.get(str(quest), {})
        if not task.get("Formal") or not quests.script(quest) or not session.quests.ready(quest, task):
            continue
        if not session.quests.ready(quest, quests.script(quest)["TaskData"]):
            continue
        marker = create(session, row, "InteractExplorationEntity", taskID=quest)
        if marker:
            session.area_tasks[marker] = quest


def create(session, row, kind, **props):
    import missions
    import steps
    script = row["etsName"]
    things = steps.level(script)
    key = row["onlyKey"].removeprefix(script + "_")
    if things.get(key, {}).get("Type") != kind:
        return None
    thing = things[key]
    own = thing["Property"]
    fields = ("targetPos", "targetSize", "viewEffectID", "targetFOV", "targetType") if kind == "DestinationViewPoint" else ("showEnterPhaseEffect",)
    return session.create_in_space(kind, {
        **missions.ids({**things, key: {**thing, "script": script}}, key),
        "charid": own["charid"], "explorationID": row["explorationID"],
        **{name: own[name] for name in fields if name in own},
        "Interact_cfgs": [gate.interact_cfg(INTERACT, "")], **props}, row["position"])


def sync_photo(session, number):
    session.entity_call("Destination.BitsetAutoSyncFunc", "viewPointRecord", number, True, eid=session.avatar_id)


def photo(session, number, action):
    """Keep the entity for the camera callback until the UI closes. Only a started photo can earn credit."""
    if type(number) is not int or number not in getattr(session, "photo_spots", {}):
        return
    if action == "start":
        session.taking_photo = number
        return
    if action == "close" and number in session.avatar.get("sights", []):
        session.remove_entity(session.photo_spots.pop(number))
    if number != session.taking_photo:
        return
    session.taking_photo = None
    if action != "success" or number in session.avatar.get("sights", []):
        return
    session.avatar.setdefault("sights", []).append(number)
    gate.DB.save()
    sync_photo(session, number)
    area = sights()[number]["bubbleID"]
    if record := records(session.avatar).get(area):
        session.set_attr(session.avatar_id, [RECORD, area], record)


def use(session, eid, choice):
    if choice == OPEN:
        import strikes
        number = getattr(session, "area_chests", {}).pop(eid, None)
        if number is None or number in session.avatar.get("areaChests", []):
            return
        session.avatar.setdefault("areaChests", []).append(number)
        gate.DB.save()
        session.set_props(eid, {"Status_state": strikes.OPENED, "Interact_enable": 0})
        area = chests()[number]["bubbleID"]
        if record := records(session.avatar).get(area):
            session.set_attr(session.avatar_id, [RECORD, area], record)
        return
    if choice != INTERACT:
        return
    quest = getattr(session, "area_tasks", {}).pop(eid, None)
    if quest:
        session.remove_entity(eid)
        if str(quest) not in session.quests.active() and str(quest) not in session.quests.finished():
            session.quests.accept(quest)
