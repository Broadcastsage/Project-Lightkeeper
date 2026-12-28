"""Where one may call the Sparrow (server/sparrow.py) without the game: python -I tools/test_sparrow.py [folder with the tables]"""
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: tools/dis.py is not the dis of Python
from simfight import check, combat, done, session

HAVEN, JIANGSHI, NOWHERE = 100101, 100201, 1
spaces, dungeons = combat.table("SpaceData"), combat.table("DungeonData")


def calls(spaceno, dungeon=None, lend=False):
    """Whether he has a Sparrow after calling one there."""
    me = session()
    me.spaceno, me.dungeon, made = spaceno, dungeon, []
    me.create_in_space = lambda kind, *rest, **more: made.append(kind) or b"S" * 16
    if lend:
        me.sparrow.lend()
    else:
        me.cs_Vehicle__Summon(me.avatar_id, {"charid": "v1001", "summonPos": [0.0, 0.0, 0.0], "summonDir": 0.0})
    return made == ["SparrowVehicle"] and me.sparrow.eid is not None


def dungeon(vehicle, allowed):
    """One with this column in a place that allows a Sparrow, or not."""
    return next((int(row["spaceno"]), int(n)) for n, row in dungeons.items() if row.get("vehicle") == vehicle
                and bool(spaces.get(str(row.get("spaceno")), {}).get("enableCallVehicle")) == allowed and str(row.get("spaceno")) in spaces)


check("not in Haven", calls(HAVEN), False)
check("in Jiangshi", calls(JIANGSHI), True)
check("a dungeon where one can", calls(*dungeon(0, True)), True)
check("a dungeon that forbids it", calls(*dungeon(1, True)), False)
check("a place that forbids it", calls(*dungeon(0, False)), False)
check("a place that is not in the tables", calls(NOWHERE), True)
check("an unknown place still respects a dungeon ban", calls(NOWHERE, dungeon(1, True)[1]), False)
check("a mission lends him one anywhere", calls(HAVEN, lend=True), True)
done()
