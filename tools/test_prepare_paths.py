"""Local patch lookup with a game copy outside the project. No game files needed."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import prepare
sys.path.append(os.path.join(prepare.ROOT, "server"))
import drserver


class Paths(unittest.TestCase):
    def test_relative_arguments(self):
        with patch.object(sys, "argv", ["prepare", "--dump", "another copy", "--loader", "loader.exe"]), \
                patch.object(prepare, "alone"), patch.object(prepare, "prepare", return_value="done") as run:
            prepare.main()
        args = run.call_args.args[0]
        self.assertEqual(args.dump, os.path.abspath("another copy"))
        self.assertEqual(args.loader, os.path.abspath("loader.exe"))

    def test_patch_from_selected_copy(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "project"
            selected = Path(folder) / "another copy"
            overrides, local = drserver.content_paths(root)
            content, external = drserver.content_paths(root, selected)
            self.assertEqual(content, overrides)
            self.assertTrue(Path(local).is_relative_to(root / "dump"))
            self.assertTrue(Path(external).is_relative_to(selected))
            host, path = "test.update.easebar.com", "/pl/Global_example"
            override = Path(content) / host / path.lstrip("/")
            with patch.object(drserver, "CONTENT_DIR", content), patch.object(drserver, "DUMP_PATCH_DIR", external):
                for file in (Path(local) / "example", Path(external) / "example", override):
                    file.parent.mkdir(parents=True)
                    file.touch()
                    result = drserver.cdn_file(host, path)
                    if file.parent == Path(local):
                        self.assertIsNone(result)
                    else:
                        self.assertEqual(Path(result), file)


if __name__ == "__main__":
    unittest.main()
