"""Area quests, for python -I tools/test_exploration.py [TABLES]. Needs the corresponding levels next to tables."""
import itertools
import json
import os
import sys
from unittest.mock import Mock, patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import batteries  # noqa: E402
import holds  # noqa: E402
import rides  # noqa: E402
import steps  # noqa: E402
import trackers  # noqa: E402
import combat  # noqa: E402
import enemies  # noqa: E402
import exploration  # noqa: E402
import gate  # noqa: E402
import prologue  # noqa: E402
import quests  # noqa: E402

enemies.LEVELS = os.path.join(os.path.dirname(gate.TABLES), "levels")
offers = exploration.offers()
if not offers:
    sys.exit("Missing exploration tables. Run tools/gamedata.py first.")


def check(label, actual, expected):
    simfight.check(label, float(actual == expected), 1)


session = simfight.session()
session.later = Mock()
entities = itertools.count()
session.create_in_space = lambda *args: str(next(entities)).encode()
session.remove_entity = Mock()
session.quests.accept = Mock()
seen, photos = set(), set()
for key, space in combat.table("SpaceData").items():
    if not space.get("isDestination"):
        continue
    session.spaceno = int(key)
    session.scripts = space.get("serverSpaceTaskOppositePhaseEvents", [])
    exploration.arrive(session)
    seen.update(session.area_tasks.values())
    photos.update(session.photo_spots)
    if session.area_tasks and not session.quests.accept.called:
        eid, quest = next(iter(session.area_tasks.items()))
        exploration.use(session, eid, -1)
        session.quests.accept.assert_not_called()
        exploration.use(session, eid, exploration.INTERACT)
        exploration.use(session, eid, exploration.INTERACT)
        session.quests.accept.assert_called_once_with(quest)
        session.remove_entity.assert_called_once_with(eid)
        session.quests.active()[str(quest)] = {}
        exploration.arrive(session)
        check("active quest has no marker", quest in session.area_tasks.values(), False)
        session.quests.active().clear()
        session.dungeon = 1
        exploration.arrive(session)
        check("no markers in a mission", session.area_tasks, {})
        session.dungeon = None
check("all area quests have markers", seen, set(offers))
check("no progress on a fresh save", exploration.records(session.avatar), {})


def play(task):
    """Use the marker, then follow the normal success path without network, travel, rewards or unrelated quests."""
    player = simfight.session()
    player.spaceno = quests.script(task)["TaskData"]["task_spacenos"][0]
    player.scripts = combat.table("SpaceData")[str(player.spaceno)]["serverSpaceTaskOppositePhaseEvents"]
    player.create_in_space = lambda *args: str(next(entities)).encode()
    for name in ("remove_entity", "entity_call", "set_attr", "set_props", "later", "log"):
        setattr(player, name, Mock())
    player.rewards.give = player.handbook.check = player.quests.look = player.quests.show_people = Mock()
    player.quests.loading = lambda: False
    player.quests.bring = lambda *args: False
    exploration.arrive(player)
    marker = next(eid for eid, offered in player.area_tasks.items() if offered == task)
    player.cs_Interact__OnInteractEnd(marker, exploration.INTERACT)
    check(f"accept area quest {task}", str(task) in player.quests.active(), True)
    for _ in range(30):
        if str(task) in player.quests.finished():
            check(f"one record for {task}", sum(r["value"] for r in exploration.records(player.avatar).values()), 10)
            return player.quests.finished()[str(task)]
        node = player.quests.node(task)
        param = node["Param"]
        work = player.quests.work.get(task)
        player.position = steps.spot(param) or player.position
        if isinstance(work, steps.Use):
            player.quests.use(next(iter(work.things)), param.get("interactID") or steps.INTERACT)
        elif isinstance(work, rides.Ride):
            for pos, _ in work.points:
                player.position = pos
                work.look()
        elif isinstance(work, trackers.Follow):
            player.cs_FinishCurveMotionPath(work.guide)
        elif isinstance(work, steps.Wound):
            player.monsters[work.eid] = 0
            work.look()
            work.later.assert_called_with(1.0, work.goes)
            work.goes()
        elif isinstance(work, holds.Hold):
            player.position = work.point.spot
            work.look()
            simfight.clock[0] += work.seconds + 1
            work.look()
        elif isinstance(work, batteries.Carry):
            work.used(work.core)
            check(f"carrying the core for {task}", bool(work.own), True)
            work.used(work.machine)
        elif isinstance(work, steps.Fight):
            for eid in list(getattr(work, "targets", {})):
                work.hit(eid)
            for _ in range(70):
                work.later.reset_mock()
                for eid in work.here:
                    player.monsters[eid] = 0
                work.look()
                if work.later.call_args.args[1] == work.end:
                    work.end()
                    break
            else:
                raise AssertionError((task, param["idx"], "fight did not end"))
        elif node["Type"] in quests.BY_CLIENT:
            player.quests.reported(task, player.quests.active()[str(task)]["node"])
        else:
            raise AssertionError((task, param["idx"], node["Type"]))
    raise AssertionError((task, "quest did not finish"))


# Advance timers by hand. Enemy deaths and the player's position are simulated.
with patch.object(steps.Step, "later"), patch("asyncio.get_running_loop", return_value=Mock()):
    completed = {str(task): play(task) for task in sorted(offers)}
check("all area quest paths completed", len(completed), 46)
session.avatar["questsDone"] = completed
records = exploration.records(session.avatar)
check("all six areas", sorted(r["value"] for r in records.values()), [60, 70, 80, 80, 80, 90])
check("one credit per quest", sum(sum(r["finishedEntries"].values()) for r in records.values()), len(offers))
session.set_attr = Mock()
exploration.finished(session, quest)
area = offers[quest]["bubbleID"]
session.set_attr.assert_called_once_with(session.avatar_id, [exploration.RECORD, area], records[area])
session.rewards.props({"Backpack_weaponData": {}, "Role_roleData": {}})
session.rewards.give = Mock(wraps=session.rewards.give)
for area, record in records.items():
    session.rewards.give.reset_mock()
    for bad in (1, 79, 180, 300, "80", None):
        exploration.claim(session, area, bad)
    session.rewards.give.assert_not_called()
    if record["value"] >= 80:
        with patch.object(session.rewards, "give", side_effect=lambda name: {name: {"items": {}}}):
            exploration.claim(session, area, 80)
        check("empty payout can be retried", exploration.records(session.avatar)[area]["rewardRecord"], [])
    session.cs_Destination__ReceiveExplorationStageReward(session.avatar_id, area, 80)
    session.avatar = json.loads(json.dumps(session.avatar))
    inventory = dict(session.avatar.get("items", {}))
    exploration.claim(session, area, 80)
    check("inventory after repeat", session.avatar.get("items", {}), inventory)
    earned = record["value"] >= 80
    check("one payment even after a reload", session.rewards.give.call_count, int(earned))
    check("claim by threshold", exploration.records(session.avatar)[area]["rewardRecord"], [80] if earned else [])

check("rewards reached the inventory", bool(session.avatar.get("items")), True)
check("at least one photo marker", bool(photos), True)
session = simfight.session()
session.later = Mock()
session.photo_spots = {number: str(number).encode() for number in photos}
session.taking_photo = None
session.remove_entity = Mock()
session.entity_call = Mock()
one = min(photos)
session.cs_Destination__OnViewPointPhotoSuccess(session.avatar_id, one)
session.cs_Destination__OnViewPointPhotoStart(session.avatar_id, one)
session.cs_Destination__OnViewPointPhotoCancel(session.avatar_id, one)
session.cs_Destination__OnViewPointPhotoSuccess(session.avatar_id, one)
check("cancel or success without start", exploration.records(session.avatar), {})
for number in photos:
    session.cs_Destination__OnViewPointPhotoStart(session.avatar_id, number)
    session.cs_Destination__OnViewPointPhotoSuccess(session.avatar_id, number)
    session.cs_Destination__OnViewPointPhotoSuccess(session.avatar_id, number)
    assert number in session.photo_spots
    session.cs_Destination__OnViewPointPhotoClose(session.avatar_id, number)
check("remove markers on close", session.photo_spots, {})
check("one notification per sight", session.entity_call.call_count, len(photos))
check("photo credit after reload", sum(r["value"] for r in exploration.records(json.loads(json.dumps(session.avatar))).values()), 10 * len(photos))
session.avatar["questsDone"] = completed.copy()
combined = exploration.records(session.avatar)
for area, record in records.items():
    check("photo points added to quest points", combined[area]["value"], record["value"] + 40)
session.scripts = []
session.entity_call.reset_mock()
exploration.arrive(session)
exploration.arrive(session)
check("sync sight bits once on login", session.entity_call.call_count, len(photos))
# During travel the old interaction and camera callbacks can arrive before the next map is populated.
traveller = simfight.session()
traveller.quests.accept = Mock()
traveller.area_tasks = {b"previous": quest}
traveller.photo_spots = {one: b"camera"}
traveller.cs_Destination__OnViewPointPhotoStart(traveller.avatar_id, one)
exploration.leave(traveller)
exploration.use(traveller, b"previous", exploration.INTERACT)
traveller.cs_Destination__OnViewPointPhotoSuccess(traveller.avatar_id, one)
traveller.quests.accept.assert_not_called()
check("no photo credit after travel", exploration.records(traveller.avatar), {})
check("no pending photo after travel", traveller.taking_photo, None)
# A chest counts once across visits and reloads. No puzzle rewards or unconfirmed item drops.
boxes = exploration.chests()
prizes = {row.get("boxOnlyKey") for row in combat.table("Ets2Data/DestGamePlayData").values()}
check("no puzzle boxes", any(row["onlyKey"] in prizes for row in boxes.values()), False)
session.create_in_space = lambda *args: str(next(entities)).encode()
give = session.rewards.give
session.rewards.give = Mock()
for area in combined:
    session.spaceno = area
    session.scripts = combat.table("SpaceData")[str(area)]["serverSpaceTaskOppositePhaseEvents"]
    exploration.arrive(session)
    check("eight standalone chests", len(session.area_chests), 8)
    session.dungeon = 1
    exploration.arrive(session)
    check("no boxes in dungeons", session.area_chests, {})
    session.dungeon = None
    exploration.arrive(session)
    old = next(iter(session.area_chests))
    exploration.leave(session)
    exploration.use(session, old, exploration.OPEN)
    check("old marker gives no points", exploration.records(session.avatar)[area], combined[area])
    exploration.arrive(session)
    for eid, number in list(session.area_chests.items()):
        check("in the correct area", boxes[number]["bubbleID"], area)
        session.cs_Interact__OnInteractEnd(eid, exploration.INTERACT)
        check("wrong choice leaves the box", eid in session.area_chests, True)
        session.cs_Interact__OnInteractEnd(eid, exploration.OPEN)
        session.cs_Interact__OnInteractEnd(eid, exploration.OPEN)
        check("one record per box", session.avatar["areaChests"].count(number), 1)
    session.avatar = json.loads(json.dumps(session.avatar))
    exploration.arrive(session)
    check("opened boxes stay gone", session.area_chests, {})
    check("ten points per box after reload", exploration.records(session.avatar)[area]["value"], combined[area]["value"] + 80)
session.rewards.give.assert_not_called()
session.rewards.props({"Backpack_weaponData": {}, "Role_roleData": {}})
session.rewards.give = Mock(wraps=give)
for area in combined:
    exploration.claim(session, area, 180)
    exploration.claim(session, area, 180)
    check("second threshold", exploration.records(session.avatar)[area]["rewardRecord"], [180])
check("one payment per area", session.rewards.give.call_count, len(combined))
# Each shooting sequence reveals its own chest only after the last distinct hit.
ranges = exploration.ranges()
check("thirty complete shooting puzzles", len(ranges), 30)
check("all targets including the one with only translation", sum(len(balls) for _, balls in ranges.values()), 178)
for area in (100201, 100202, 100203):
    session.spaceno = area
    session.scripts = combat.table("SpaceData")[str(area)]["serverSpaceTaskOppositePhaseEvents"]
    exploration.arrive(session)
    check("ten first targets", len(session.area_targets), 10)
    check("no puzzle box before solving", session.area_chests, {})
    old = next(iter(session.area_targets))
    exploration.leave(session)
    check("old shots ignored after travel", exploration.hit(session, old), False)
    exploration.arrive(session)
    before = exploration.records(session.avatar)[area]["value"]
    for number, (row, balls) in ranges.items():
        if row["bubbleID"] != area:
            continue
        for index, (key, pos) in enumerate(balls):
            eid, = [eid for eid, state in session.area_targets.items() if state == (number, index)]
            check("no early chest", session.area_chests, {})
            hit = {prologue.KEY_TARGET_ID: eid.decode(), prologue.KEY_HIT_POS: pos}
            session.cs_SkillLite__HandleTotalSkillLiteEventFromRPC(session.avatar_id, [
                (session.avatar_id.decode(), prologue.CMD_HIT, {prologue.KEY_ID: 1, 16: [hit]})])
            check("no second credit for a stale hit", exploration.hit(session, eid), False)
        chest, = session.area_chests
        check("the linked treasure", session.area_chests[chest], number)
        check("credit waits for opening", exploration.records(session.avatar)[area]["value"], before)
        session.cs_Interact__OnInteractEnd(chest, exploration.OPEN)
        before += 10
        check("one puzzle credit", exploration.records(session.avatar)[area]["value"], before)
    session.avatar = json.loads(json.dumps(session.avatar))
    exploration.arrive(session)
    check("no solved puzzles on return", session.area_targets, {})
    check("no opened puzzle chests on return", session.area_chests, {})
    check("shooting progress survives reload", exploration.records(session.avatar)[area]["value"], before)
# Each anglerfish starts on this visit and reveals just its own chest at the end.
chases = exploration.chases()
check("eighteen anglerfish", len(chases), 18)
session.set_attr = Mock()
for area, count in ((100301, 7), (100302, 7), (100303, 4)):
    session.spaceno = area
    session.scripts = combat.table("SpaceData")[str(area)]["serverSpaceTaskOppositePhaseEvents"]
    session.later.reset_mock()
    exploration.arrive(session)
    old = next(iter(session.area_guides))
    exploration.leave(session)
    session.set_attr.reset_mock()
    for call in session.later.call_args_list:
        call.args[2]()
    session.set_attr.assert_not_called()
    session.later.reset_mock()
    exploration.arrive(session)
    session.cs_FinishCurveMotionPath(old)
    check("old guide ignored", session.area_chests, {})
    check("guides in area", len(session.area_guides), count)
    for call in session.later.call_args_list:
        call.args[2]()
    before = exploration.records(session.avatar)[area]["value"]
    for eid, number in list(session.area_guides.items()):
        row, model, path = chases[number]
        check("chase area", row["bubbleID"], area)
        session.set_attr.assert_any_call(eid, ["Hosting_hostingData", "route"], path)
        session.cs_FinishCurveMotionPath(eid)
        session.cs_FinishCurveMotionPath(eid)
        chest, = session.area_chests
        check("chase treasure", session.area_chests[chest], number)
        check("no points before opening", exploration.records(session.avatar)[area]["value"], before)
        session.cs_Interact__OnInteractEnd(chest, exploration.OPEN)
        before += 10
    session.avatar = json.loads(json.dumps(session.avatar))
    exploration.arrive(session)
    check("no finished chases on return", session.area_guides, {})
    check("chase progress survives reload", exploration.records(session.avatar)[area]["value"], before)
# The vision device reveals the real targets together. A different order or a stale shot cannot skip one.
mists = exploration.mists()
check("twelve mist puzzles", len(mists), 12)
for area in (100301, 100302, 100303):
    session.spaceno = area
    session.scripts = combat.table("SpaceData")[str(area)]["serverSpaceTaskOppositePhaseEvents"]
    exploration.arrive(session)
    check("four devices", len(session.area_targets), 4)
    before = exploration.records(session.avatar)[area]["value"]
    for device, (number, index) in list(session.area_targets.items()):
        check("vision device", index, None)
        check("device hit", exploration.hit(session, device), True)
        check("device cannot reveal twice", exploration.hit(session, device), False)
        markers = [eid for eid, (n, _) in session.area_targets.items() if n == number]
        check("four real targets", len(markers), 4)
        for eid in reversed(markers):
            check("no early reveal", session.area_chests, {})
            check("one hit", exploration.hit(session, eid), True)
            check("no repeat", exploration.hit(session, eid), False)
        chest, = session.area_chests
        check("matching chest", session.area_chests[chest], number)
        session.cs_Interact__OnInteractEnd(chest, exploration.OPEN)
    session.avatar = json.loads(json.dumps(session.avatar))
    exploration.arrive(session)
    check("no repeat devices", session.area_targets, {})
    check("mist points after reload", exploration.records(session.avatar)[area]["value"], before + 40)
session.rewards.give.reset_mock()
for area in combined:
    exploration.claim(session, area, 300)
    exploration.claim(session, area, 300)
    expected = [180] if area == 100303 else [180, 300]
    check("final threshold where reachable", exploration.records(session.avatar)[area]["rewardRecord"], expected)
check("one payout per eligible area", session.rewards.give.call_count, 5)
# A solution reveals only that puzzle's chest. On the last map this unlocks the final reward.
check("twelve alignment puzzles", len(exploration.alignments()), 12)
for area in (100301, 100302, 100303):
    session.spaceno = area
    session.scripts = combat.table("SpaceData")[str(area)]["serverSpaceTaskOppositePhaseEvents"]
    exploration.arrive(session)
    old = next(iter(session.area_alignments))
    exploration.leave(session)
    exploration.arrive(session)
    check("old alignment ignored", exploration.hit(session, old), False)
    check("no solution from a prior visit", session.area_chests, {})
    check("four puzzles", len(session.area_alignments), 4)
    before = exploration.records(session.avatar)[area]["value"]
    for eid, (number, symbols) in list(session.area_alignments.items()):
        check("four parts", len(symbols), 4)
        _, _, _, (a, b) = exploration.alignments()[number]
        session.position = [(x + y) / 2 for x, y in zip(a, b)]
        exploration.hit(session, eid)
        check("no solution from inside the row", session.area_chests, {})
        session.position = [x + (x - y) / 2 for x, y in zip(a, b)]
        check("hit from the end", exploration.hit(session, eid), True)
        check("no repeat", exploration.hit(session, eid), False)
        chest, = session.area_chests
        check("matching reward", session.area_chests[chest], number)
        check("no reward before opening", exploration.records(session.avatar)[area]["value"], before)
        session.cs_Interact__OnInteractEnd(chest, exploration.OPEN)
        before += 10
    session.avatar = json.loads(json.dumps(session.avatar))
    exploration.arrive(session)
    check("completed alignments stay complete", session.area_alignments, {})
    check("points survive a reload", exploration.records(session.avatar)[area]["value"], before)
exploration.claim(session, 100303, 300)
exploration.claim(session, 100303, 300)
check("final area payout", session.rewards.give.call_count, 6)
# The level starts provide six different switch boards. Replay short solutions from those states.
solutions = {
    "RSR_CabalContainer1": [(0, 0), (1, 0), (1, 3)],
    "RSR_CabalContainer2": [(0, 1), (1, 2), (0, 3)],
    "RSR_CabalContainer3": [(0, 1), (0, 0), (0, 3)],
    "RSR_CabalContainer4": [(1, 1), (1, 3)],
    "RSR_CabalContainer5": [(0, 4), (0, 0), (0, 2)],
    "RSR_CabalContainer6": [(1, 1), (0, 2)],
}
seen = set()
for area in (100301, 100302):
    session.spaceno = area
    session.scripts = combat.table("SpaceData")[str(area)]["serverSpaceTaskOppositePhaseEvents"]
    exploration.arrive(session)
    old = next(iter(session.area_switches))
    exploration.leave(session)
    check("no shots from a previous visit", exploration.hit(session, old), False)
    exploration.arrive(session)
    while session.area_switches:
        board, _ = next(iter(session.area_switches.values()))
        script = board.box["etsName"]
        check("one panel per script", script in seen, False)
        seen.add(script)
        initial = set(board.on)
        for move in range(2):
            eid = board.balls[0, 0]
            check("switch responds", exploration.hit(session, eid), True)
            check("switch toggles the corner and two neighbours", board.on,
                  initial ^ {(0, 0), (0, 1), (1, 0)}.intersection(board.places) if move == 0 else initial)
            check("replaced switch ignores repeats", exploration.hit(session, eid), False)
        check("same switch twice restores state", board.on, initial)
        for pos in solutions[script]:
            check("no chest before solving", session.area_chests, {})
            check("shoot cell", exploration.hit(session, board.balls[pos]), True)
        check("panel cleared", board.balls, {})
        chest, = session.area_chests
        check("correct chest", session.area_chests[chest], board.box["treasureID"])
        session.cs_Interact__OnInteractEnd(chest, exploration.OPEN)
    session.avatar = json.loads(json.dumps(session.avatar))
    exploration.arrive(session)
    check("no switches after reopening save", session.area_switches, {})
check("all six panels", seen, set(solutions))
for area, record in exploration.records(session.avatar).items():
    check("all entries reach the area maximum", record["value"], combat.table("BubbleExplorationData")[str(area)]["maxValue"])
simfight.done()
