"""Rooms of the Realm of the Nine where something is captured, without the game: python -I tools/test_nine_capture.py. Needs your own runtime/tables
and runtime/levels. The step of such a room once had the same name as a place in a strike (courses.Acts.claim), and the room began with an error."""
import os
import sys
import unittest

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import combat  # noqa: E402
import missions  # noqa: E402
import nine  # noqa: E402
import prologue  # noqa: E402

try:
    KINDS = {int(room): row["levelType"] for pool in combat.table("DungeonCrawlLevelData").values() for room, row in pool.items()}
    ROOMS = [room for room, kind in sorted(KINDS.items()) if kind in nine.CAPTURES and nine.zones.points(room)]
except (OSError, KeyError):
    KINDS, ROOMS = {}, []


@unittest.skipUnless(ROOMS, "DungeonCrawlLevelData or the level scripts are missing: run Prepare again")
class Capture(unittest.TestCase):
    def test_every_step_begins(self):
        """In all rooms of all towers: nothing in a step is taken for something else."""
        for room in KINDS:
            with self.subTest(room=room):
                session = simfight.session()
                session.dungeon = room
                for step in nine.plan(room):
                    session.acts.begin(step)
                self.assertIsNone(session.acts.zone)

    def test_places_in_missions(self):
        """There a "zone" is what courses.Acts.claim takes: a thing of the level script, and seconds."""
        for dungeon in map(int, combat.table("DungeonData")):
            for step in () if dungeon in KINDS else prologue.story_of(dungeon) or ():
                if "zone" in step:
                    with self.subTest(dungeon=dungeon):
                        key, seconds = step["zone"]
                        if key is None:  # a drill of the Guild Campaign (missions.guild_patrol): then the step says where it is
                            self.assertEqual(len(step["at"]), 3)
                        else:
                            self.assertIn(key, missions.script(dungeon))
                        self.assertGreater(seconds, 0)

    def test_the_tower_makes_the_zone(self):
        for room in ROOMS:
            with self.subTest(room=room):
                self.assertEqual([step["capture"] for step in nine.plan(room) if "capture" in step], [room])


if __name__ == "__main__":
    unittest.main()
