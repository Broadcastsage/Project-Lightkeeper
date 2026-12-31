"""What the server does without some of the level scripts: Shifting Gates stays shut, and the log says why. And how near to a pond one can fish.
python -I tools/test_missing_levels.py. Needs your own runtime/tables and runtime/levels, see simfight.py."""
import math
import os
import sys
import unittest
from unittest.mock import patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402, F401
import combat  # noqa: E402
import fishing  # noqa: E402
import gate  # noqa: E402
import missions  # noqa: E402
import trove  # noqa: E402

MATCH = next(int(key) for key, rule in combat.table("ActivityRuleData").items() if 490101 in (rule.get("dungeonList") or []))


class Missing(unittest.TestCase):
    def setUp(self):
        missions.lacks.cache_clear()
        self.addCleanup(missions.lacks.cache_clear)

    def test_whole(self):
        self.assertEqual(trove.dungeon(MATCH), 490101)

    def test_without_one(self):
        exists = os.path.exists
        for name in (*missions.names(490101), trove.ENEMIES):
            missions.lacks.cache_clear()
            with self.subTest(name), patch.object(gate, "LOGF") as log, \
                    patch.object(missions.os.path, "exists", lambda path: name + ".json" not in str(path) and exists(path)):
                self.assertIsNone(trove.dungeon(MATCH))
                self.assertIsNone(trove.dungeon(MATCH))
                log.assert_called_once()
                self.assertIn(name, log.call_args.args[0])


class Ponds(unittest.TestCase):
    def test_from_the_marker(self):
        """The map brings the player to the marker of a pond, and there he can fish."""
        markers = [row for row in combat.table("DestinationMapData").values() if row.get("fishPondId") in fishing.WATER]
        self.assertEqual(len(markers), len(fishing.WATER))
        for row in markers:
            height, places, around = fishing.WATER[row["fishPondId"]]
            self.assertLessEqual(min(math.dist(row["Position"], (x, height, z)) for x, z in places) - around, fishing.NEAR)


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
