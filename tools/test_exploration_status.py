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
            (root / "levels/present.json").write_text("{}")
            for name in status.TABLES:
                rows = {i: {"destID": dest, "etsName": script, "explorationID": entry}
                        for i, (dest, script, entry) in enumerate([
                            (1002, "present", 1), (1002, "missing", 2), (1004, "missing", 3),
                            (1003, "unused", 0), (1003, " ", 4), (1003, None, 5)])}
                (root / "tables" / (name + ".json")).write_text(json.dumps(rows))
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(status.report(root), ["missing"])
            self.assertIn("Ceres: 0/1", output.getvalue())
            self.assertIn("Jiangshi: 1/2", output.getvalue())
            self.assertNotIn("Red Sea Rift", output.getvalue())

    def test_missing_tables(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(status.report(folder), [])
            for name in status.TABLES:
                self.assertIn(name, output.getvalue())


if __name__ == "__main__":
    unittest.main()
