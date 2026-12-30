"""Run with python -I tools/test_exploration_status.py. No game files needed."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.append(str(Path(__file__).resolve().parent))
import exploration_status as status  # noqa: E402


class Coverage(unittest.TestCase):
    def test_destinations(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "tables/Ets2Data").mkdir(parents=True)
            (root / "levels").mkdir()
            (root / "levels/present.json").write_text(json.dumps({"Entities": {
                "photo": {"Type": "DestinationViewPoint"}, "quest": {"Type": "InteractExplorationEntity"},
                "box": {"Type": "SceneTreasureBox"}, "panel": {"Type": "PuzzleSwitchGroup"}}}))
            for name in status.TABLES:
                key = {"photos": "photo", "chests": "box", "quests": "quest", "puzzles": "panel"}[status.MARKERS[name][0]]
                rows = {i: {"destID": dest, "etsName": script, "explorationID": entry, "onlyKey": script + "_" + key if script else ""}
                        for i, (dest, script, entry) in enumerate([
                            (1002, "present", 1), (1002, "missing", 2), (1004, "missing", 3),
                            (1003, "unused", 0), (1003, " ", 4), (1003, None, 5)])}
                if name.endswith("GamePlayData"):
                    for row in rows.values():
                        row.update(gamePlayKey=row.pop("onlyKey"), typeID=16)
                (root / "tables" / (name + ".json")).write_text(json.dumps(rows))
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(status.report(root), ["missing"])
            self.assertIn("Ceres: 0/1", output.getvalue())
            self.assertIn("Jiangshi: 1/2", output.getvalue())
            self.assertIn("chests: 1/2 markers matched", output.getvalue())
            self.assertIn("puzzles: 1/2 markers matched", output.getvalue())
            self.assertNotIn("Red Sea Rift", output.getvalue())

    def test_bad_levels_and_marker_types(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "tables/Ets2Data").mkdir(parents=True)
            (root / "levels").mkdir()
            for script, content in {"broken": "{", "wrong": '{"Entities":{"spot":{"Type":"Monster"}}}',
                                    "empty": '{"Entities":{}}', "bad": '{"Entities":[]}',
                                    "ok": '{"Entities":{"spot":{"Type":"DestinationViewPoint"}}}'}.items():
                (root / "levels" / (script + ".json")).write_text(content)
            rows = {s: dict(etsName=s, onlyKey=s + "_spot", destID=1004, explorationID=1)
                    for s in ("broken", "wrong", "empty", "bad", "ok", "gone")}
            (root / "tables/Ets2Data/DestViewPointData.json").write_text(json.dumps(rows))
            (root / "tables/Ets2Data/DestGamePlayData.json").write_text("[]")
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(status.report(root), ["bad", "broken", "empty", "gone", "wrong"])
            self.assertIn("Ceres: 3/6 exploration scripts readable, 1 missing, 2 invalid", output.getvalue())
            self.assertIn("photos: 1/6 markers matched", output.getvalue())
            self.assertIn("unreadable Ets2Data/DestGamePlayData", output.getvalue())

    def test_puzzle_controllers(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "tables/Ets2Data").mkdir(parents=True)
            (root / "levels").mkdir()
            (root / "levels/room_1.json").write_text(json.dumps({"Entities": {
                "panel": {"Type": "PuzzleSwitchGroup"}, "other": {"Type": "Unknown"}}}))
            rows = {i: dict(etsName="room_1", gamePlayKey="room_1_" + key, typeID=kind, destID=1003, explorationID=i)
                    for i, (key, kind) in enumerate([("panel", 16), ("panel", 5), ("other", 99), ("missing", 99)], 1)}
            (root / "tables/Ets2Data/DestGamePlayData.json").write_text(json.dumps(rows))
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(status.report(root), ["room_1"])
            self.assertIn("puzzles: 2/4 markers matched", output.getvalue())

    def test_missing_tables(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(status.report(folder), [])
            for name in status.TABLES:
                self.assertIn(name, output.getvalue())


if __name__ == "__main__":
    unittest.main()
