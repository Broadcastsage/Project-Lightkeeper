"""The exploration of the destinations (docs/exploration.md). Area quests and their progress rewards."""
import collections
import functools
import math
import re
import time

import combat
import gate
import switches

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


def puzzles(kinds):
    """A puzzle and its own chest, with a matching entry and level script."""
    import steps
    boxes = {row["onlyKey"]: row for row in combat.table("Ets2Data/DestTreasureBoxData").values() if row.get("recordType") == 2}
    for row in combat.table("Ets2Data/DestGamePlayData").values():
        box = boxes.get(row.get("boxOnlyKey"))
        if not box or row.get("typeID") not in kinds or not row.get("explorationID") or row["explorationID"] != box.get("explorationID"):
            continue
        script = row["etsName"]
        things = steps.level(script)
        control = things.get(row["gamePlayKey"].removeprefix(script + "_"), {})
        chest = things.get(box["treasureKey"], {})
        if control and chest.get("Type") == "SceneTreasureBox" and box["etsName"] == script:
            # Several boxes name a neighbouring area. The puzzle and exploration entry agree.
            yield {**box, "bubbleID": row["bubbleID"]}, things, control, chest


@functools.lru_cache(None)
def ranges():
    """Shooting puzzles by treasure ID. The controller, targets and chest have a common parent in the level."""
    import missions
    found = {}
    for box, things, control, chest in puzzles((5, 11)):
        if control.get("Type") != "ShootingAreaEntity":
            continue
        parent = control["Edit"].get("parent")
        if not parent or chest["Edit"].get("parent") != parent:
            continue
        balls = {}
        for key, thing in things.items():
            if thing["Type"] != "TrackBall" or thing["Edit"].get("parent") != parent:
                continue
            pos = missions.place(thing) or thing["Property"].get("translation")
            order = re.search(r"(\d+)$", thing["Edit"]["editName"])
            if not pos or len(pos) != 3 or not order or int(order[1]) in balls:
                break
            balls[int(order[1])] = key, pos
        else:
            if balls:
                found[box["treasureID"]] = box, [balls[i] for i in sorted(balls)]
    return found


@functools.lru_cache(None)
def chases():
    """Anglerfish in the Red Sea Rift. One fish and one route per level, ending by its chest."""
    import trackers
    found = {}
    for box, things, control, _ in puzzles((12, 13)):
        fish = [thing for thing in things.values() if thing["Type"] == "Npc"]
        if control["Type"] != "DestinationUniversalGameplay" or len(fish) != 1:
            continue
        if sum(thing["Type"] == "MonsterAIPath" for thing in things.values()) != 1:
            continue
        model = combat.table("BasePrefab/NpcPrefab").get(fish[0].get("PrefabID"), {}).get("Property", {}).get("charid")
        path = trackers.way(things)
        if model and len(path) > 1 and math.dist(path[-1], box["position"]) < 10:
            found[box["treasureID"]] = box, model, path
    return found


def pursue(session, number, model, path):
    import trackers
    guides = session.area_guides
    fish = {"Edit": {}, "Property": {"activeDistance": 8.0, "curveMotionSpeed": 5.0}}
    eid = trackers.guide(session, "", None, fish, model, path)
    guides[eid] = number

    def start():
        if guides is session.area_guides and eid in guides:
            trackers.fly(session, eid, path)
    session.later(trackers.READY, session.step, start)


def arrived(session, eid):
    """Only the guide of this visit can uncover its chest."""
    number = getattr(session, "area_guides", {}).pop(eid, None)
    if number is not None:
        session.remove_entity(eid)
        show_chest(session, chases()[number][0])


@functools.lru_cache(None)
def mists():
    """Shoot the vision device to reveal the real targets, ignoring decoys."""
    import missions
    found = {}
    for box, things, control, _ in puzzles((20,)):
        if control["Type"] != "DestinationUniversalGameplay":
            continue
        devices, targets = [], []
        for key, thing in things.items():
            if thing["Type"] == "GiveBuffDestructible":
                devices.append((key, missions.place(thing)))
            elif thing["Type"] == "Destructible" and "real" in thing["Edit"].get("editName", "").lower():
                targets.append((key, missions.place(thing)))
        if len(devices) == 1 and len(targets) == 4 and all(pos for _, pos in devices + targets):
            found[box["treasureID"]] = box, devices[0], targets
    return found


@functools.lru_cache(None)
def alignments():
    """Four effects on a line and a single target at one of them."""
    import missions
    found = {}
    for box, things, control, _ in puzzles((19,)):
        groups = [t for t in things.values() if t["Type"] == "EffectAlignPuzzle"]
        targets = [(k, missions.place(t)) for k, t in things.items() if t["Type"] == "Destructible"]
        if control["Type"] != "DestinationUniversalGameplay" or len(groups) != 1 or len(targets) != 1:
            continue
        effects = [e["Property"] for e in groups[0]["Property"].get("effects", [])]
        if len(effects) != 4 or not targets[0][1]:
            continue
        points = [e["effectPos"] for e in effects]
        if min(math.dist(targets[0][1], p) for p in points) < 1:
            ends = max(((p, q) for p in points for q in points), key=lambda pair: math.dist(*pair))
            found[box["treasureID"]] = box, targets[0], effects, ends
    return found


def aligned(pos, ends):
    """Outside the row of effects and within four metres of its line, allowing for the player's height."""
    a, b = ends
    length = math.dist(a, b)
    if not length:
        return False
    eye = [pos[0], pos[1] + 1.5, pos[2]]
    axis = [(y - x) / length for x, y in zip(a, b)]
    along = sum((x - y) * u for x, y, u in zip(eye, a, axis))
    closest = [x + along * u for x, u in zip(a, axis)]
    return not 0 < along < length and math.dist(eye, closest) <= 4.0


def symbol(session, effect):
    return session.create_in_space("SceneModelEffect", {
        "charid": "s3127", "sceneEffectIDStr": effect["effectID"], "rotation": effect["effectRotation"],
        "effectScale": effect["effectScale"], "effectLevel": 3, "playSpeed": 1.0, "createTime": time.time()}, effect["effectPos"])


def treasure(number):
    if number in chests():
        return chests()[number]
    for source in (ranges, chases, mists, alignments, switches.panels):
        if puzzle := source().get(number):
            return puzzle[0]
    return None


def show_chest(session, row):
    import strikes
    number = row["treasureID"]
    eid = create(session, row, "SceneTreasureBox", treasureID=number, Status_state=strikes.CLOSED,
                 BornStatus_bornState=2, **strikes.usable(OPEN, 0, None))
    if eid:
        session.area_chests[eid] = number


def target(session, number, index):
    """One visible target at a time. Use the stationary model from the Training Ground."""
    box, balls = ranges()[number]
    if index == len(balls):
        show_chest(session, box)
        return
    session.area_targets[ball(session, box, balls[index])] = number, index


def ball(session, box, marker):
    import missions
    import steps
    import training
    key, pos = marker
    script = box["etsName"]
    things = steps.level(script)
    ids = missions.ids({**things, key: {**things[key], "script": script}}, key)
    return session.create_in_space("TrackBall", {**training.TARGET, **ids, "createTime": time.time(),
                                                 "MovingEnt_curRot": ids["rotation"]}, pos)


def hit(session, eid):
    if switch := getattr(session, "area_switches", {}).get(eid):
        panel, cell = switch
        panel.hit(cell)
        return True
    if puzzle := getattr(session, "area_alignments", {}).get(eid):
        number, symbols = puzzle
        box, _, _, ends = alignments()[number]
        if aligned(session.position, ends):
            del session.area_alignments[eid]
            for part in [eid, *symbols]:
                session.remove_entity(part)
            show_chest(session, box)
        return True
    found = getattr(session, "area_targets", {}).pop(eid, None)
    if not found:
        return False
    number, index = found
    session.remove_entity(eid)
    if number in mists():
        box, _, targets = mists()[number]
        if index is None:
            for i, marker in enumerate(targets):
                session.area_targets[ball(session, box, marker)] = number, i
        elif not any(n == number for n, _ in session.area_targets.values()):
            show_chest(session, box)
    else:
        target(session, number, index + 1)
    return True


def records(avatar):
    """Count completed quests, distinct pictures and opened chests, including on older saves."""
    counts = collections.Counter(row["explorationID"] for quest, row in offers().items() if str(quest) in avatar.get("questsDone", {}))
    counts.update(sights()[number]["explorationID"] for number in set(avatar.get("sights", [])) if number in sights())
    for number in set(avatar.get("areaChests", [])):
        if row := treasure(number):
            counts[row["explorationID"]] += 1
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
    session.area_switches = {}
    session.area_targets, session.area_guides, session.area_alignments = {}, {}, {}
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

    def available(row):
        return row["destID"] == dest and row["etsName"] in session.scripts and row["treasureID"] not in session.avatar.get("areaChests", [])

    for row in chests().values():
        if available(row):
            show_chest(session, row)
    for number, (row, _) in ranges().items():
        if available(row):
            target(session, number, 0)
    for row, places, on in switches.panels().values():
        if available(row):
            switches.Panel(session, row, places, on)
    for number, (row, marker, effects, _) in alignments().items():
        if available(row):
            eid = ball(session, row, marker)
            session.area_alignments[eid] = number, [symbol(session, effect) for effect in effects]
    for number, (row, device, _) in mists().items():
        if available(row):
            session.area_targets[ball(session, row, device)] = number, None
    for number, (row, model, path) in chases().items():
        if available(row):
            pursue(session, number, model, path)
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
        area = treasure(number)["bubbleID"]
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
