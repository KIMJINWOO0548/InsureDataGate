import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts import build_windows_app


class WindowsDemoTests(unittest.TestCase):
    def test_package_only_contains_the_reviewed_demo_files(self):
        allowed = {
            "README.md",
            "contract.json",
            "contrast.json",
            "manifest.json",
            "cases.jsonl",
            "gold.jsonl",
            "rules.txt",
        }
        with TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "examples" / "gate-demo"
            source.mkdir(parents=True)
            for name in allowed | {"local-output.json", "personal-notes.txt"}:
                (source / name).write_bytes(name.encode())
            payload = root / "app"
            payload.mkdir()
            with patch.object(build_windows_app, "ROOT", root):
                build_windows_app.bundle_demo(payload)
            demo = payload / "examples" / "gate-demo"
            self.assertEqual({p.name for p in demo.iterdir()}, allowed)
            for name in allowed:
                self.assertEqual((demo / name).read_bytes(), name.encode())

    def test_packager_refuses_links_instead_of_copying_external_contents(self):
        with (
            TemporaryDirectory() as temp,
            patch.object(Path, "is_symlink", return_value=True),
            self.assertRaises(ValueError),
        ):
            build_windows_app.bundle_demo(Path(temp))
