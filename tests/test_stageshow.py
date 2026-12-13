import hashlib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MEDIA = ROOT / "docs/media/insuredatagate-stageshow"


class DemoGuideTests(unittest.TestCase):
    def test_new_inspection_for_each_pinned_contract(self):
        demo = ROOT / "examples/gate-demo"
        guide = (demo / "README.md").read_text(encoding="utf-8")
        self.assertTrue("새 검사" in guide, "Missing contract switch instructions")
        for name in ("contract.json", "contrast.json"):
            pin = hashlib.sha256((demo / name).read_bytes()).hexdigest()
            self.assertTrue(pin in guide, f"Missing or outdated pin for {name}")


@unittest.skipIf(
    (ROOT / "PKG-INFO").is_file(), "Demo media is outside the Python sdist"
)
class StageshowTests(unittest.TestCase):
    def test_offline_preview_has_player_and_readable_fallback(self):
        preview = ROOT / "demo/stageshow/preview.html"
        html = preview.read_text(encoding="utf-8")
        for suffix in (".mp4", ".png"):
            self.assertIn(f'="../../docs/media/{MEDIA.stem}{suffix}"', html)
        self.assertIn("<video", html)
        self.assertIn("controls", html)
        self.assertNotIn("autoplay", html.lower())
        self.assertNotIn("<script", html.lower())
        self.assertNotIn("https://", html)
        self.assertIn("10%p", html)

    def test_readme_links_local_demo_and_previews(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for suffix in (".mp4", ".png", ".gif"):
            path = MEDIA.with_suffix(suffix).relative_to(ROOT).as_posix()
            with self.subTest(path=path):
                self.assertTrue(f"]({path})" in readme or f'="{path}"' in readme)
        for name in ("GateDemo.tsx", "REHEARSAL.md"):
            self.assertTrue((ROOT / "demo/stageshow" / name).is_file(), name)

    def test_media_headers_and_preview_sizes(self):
        with MEDIA.with_suffix(".mp4").open("rb") as video:
            self.assertEqual(video.read(8)[4:], b"ftyp")
        with MEDIA.with_suffix(".gif").open("rb") as preview:
            self.assertEqual(preview.read(6), b"GIF89a")
            self.assertEqual(int.from_bytes(preview.read(2), "little"), 800)
        with MEDIA.with_suffix(".png").open("rb") as poster:
            self.assertEqual(poster.read(16), b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR")
            self.assertEqual(int.from_bytes(poster.read(4), "big"), 1280)
            self.assertEqual(int.from_bytes(poster.read(4), "big"), 720)
