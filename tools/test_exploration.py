"""Area quests, for python -I tools/test_exploration.py [TABLES]. Needs the corresponding levels next to tables."""
import json
import os
import sys
from unittest.mock import Mock

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import combat  # noqa: E402
import enemies  # noqa: E402
import exploration  # noqa: E402
import gate  # noqa: E402

enemies.LEVELS = os.path.join(os.path.dirname(gate.TABLES), "levels")
offers = exploration.offers()
if not offers:
    sys.exit("Missing exploration tables. Run tools/gamedata.py first.")


def check(label, actual, expected):
    simfight.check(label, float(actual == expected), 1)


session = simfight.session()
session.create_in_space = lambda *args: str(len(session.area_tasks)).encode()
session.remove_entity = Mock()
session.quests.accept = Mock()
seen = set()
for key, space in combat.table("SpaceData").items():
    if not space.get("isDestination"):
        continue
    session.spaceno = int(key)
    session.scripts = space.get("serverSpaceTaskOppositePhaseEvents", [])
    exploration.arrive(session)
    seen.update(session.area_tasks.values())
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
session.avatar["questsDone"] = {str(q): 1 for q in offers}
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
    session.cs_Destination__ReceiveExplorationStageReward(session.avatar_id, area, 80)
    session.avatar = json.loads(json.dumps(session.avatar))
    inventory = dict(session.avatar.get("items", {}))
    exploration.claim(session, area, 80)
    check("inventory after repeat", session.avatar.get("items", {}), inventory)
    earned = record["value"] >= 80
    check("one payment even after a reload", session.rewards.give.call_count, int(earned))
    check("claim by threshold", exploration.records(session.avatar)[area]["rewardRecord"], [80] if earned else [])

check("rewards reached the inventory", bool(session.avatar.get("items")), True)
simfight.done()
