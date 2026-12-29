import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build_site


class BuildSiteTest(unittest.TestCase):
    def test_placeholder_without_web_build(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            catalog = root / "catalog.json"
            catalog.write_text(json.dumps({"schema": 1, "branches": {"main": []}}))
            build_site.build(catalog, root / "site", "sinikebe/tiny-world-releases")
            self.assertIn("prochaine publication", (root / "site" / "index.html").read_text())

    def test_main_and_branch_builds(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            web = root / "source.zip"
            with ZipFile(web, "w") as archive:
                archive.writestr("index.html", "game")
                archive.writestr("index.wasm", "wasm")
            entry = {"web_url": "https://github.com/sinikebe/tiny-world-releases/releases/download/tag/TinyWorld-web.zip",
                     "web_sha256": "a" * 64, "tag": "tag", "branch_id": "b-test-0123456789"}
            catalog = root / "catalog.json"
            catalog.write_text(json.dumps({"schema": 1, "branches": {"main": [entry], "feature/test": [entry]}}))

            def fake_download(_entry, _repo, target):
                target.write_bytes(web.read_bytes())

            with patch.object(build_site, "download_web", fake_download):
                build_site.build(catalog, root / "site", "sinikebe/tiny-world-releases")
            main = (root / "site" / "index.html").read_text()
            branch = (root / "site" / "branches" / "b-test-0123456789" / "index.html").read_text()
            self.assertIn("href='builds.html?branch=main&amp;tag=tag'", main)
            self.assertIn("href='../../builds.html?branch=feature%2Ftest&amp;tag=tag'", branch)
            self.assertIn("feature/test", (root / "site" / "builds.html").read_text())

    def test_every_version_has_its_own_page_and_selector(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            catalog = root / "catalog.json"
            branch_id = "b-feature-0123456789"
            def entry(tag):
                return {"web_url": f"https://github.com/sinikebe/tiny-world-releases/releases/download/{tag}/TinyWorld-web.zip",
                        "web_sha256": "a" * 64, "tag": tag, "branch_id": branch_id}
            catalog.write_text(json.dumps({"schema": 1, "branches": {
                "main": [entry("main-new"), entry("main-old")],
                "feature/test": [entry("branch-new"), entry("branch-old")],
            }}))
            def fake_download(current, _repo, target):
                with ZipFile(target, "w") as archive:
                    archive.writestr("index.html", f"<html><body>{current['tag']}</body></html>")

            with patch.object(build_site, "download_web", fake_download):
                build_site.build(catalog, root / "site", "sinikebe/tiny-world-releases")
            site = root / "site"
            old_main_href = "versions/" + build_site.version_dir("main-old") + "/"
            old_branch_href = "branches/" + branch_id + "/versions/" + build_site.version_dir("branch-old") + "/"
            selector = (site / "builds.html").read_text()
            self.assertIn(f"href='./{old_main_href}'", selector)
            self.assertIn(f"href='{old_branch_href}'", selector)
            self.assertIn("data-branch='feature/test' data-tag='branch-old'", selector)
            self.assertIn("main-new", (site / "index.html").read_text())
            self.assertIn("main-old", (site / old_main_href / "index.html").read_text())
            self.assertIn("branch-new", (site / "branches" / branch_id / "index.html").read_text())
            self.assertIn("branch-old", (site / old_branch_href / "index.html").read_text())
            self.assertIn("../../builds.html?branch=main&amp;tag=main-old", (site / old_main_href / "index.html").read_text())
            self.assertIn("../../../../builds.html?branch=feature%2Ftest&amp;tag=branch-old", (site / old_branch_href / "index.html").read_text())

    def test_versions_share_the_engine_and_keep_their_own_packs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            catalog = root / "catalog.json"
            entries = []
            for tag in ("new", "old"):
                entries.append({"web_url": f"https://github.com/sinikebe/tiny-world-releases/releases/download/{tag}/TinyWorld-web.zip",
                                "web_sha256": "a" * 64, "tag": tag})
            catalog.write_text(json.dumps({"schema": 1, "branches": {"main": entries}}))

            def fake_download(entry, _repo, target):
                config = {"executable": "index", "fileSizes": {"index.wasm": 400, "index.pck": 3}}
                with ZipFile(target, "w") as archive:
                    archive.writestr("index.html", "<body><script>\nconst GODOT_CONFIG = " + json.dumps(config) + ";\n</script></body>")
                    archive.writestr("index.js", "engine")
                    archive.writestr("index.wasm", b"W" * 400)
                    archive.writestr("index.audio.worklet.js", "audio")
                    archive.writestr("index.pck", entry["tag"])

            with patch.object(build_site, "download_web", fake_download):
                build_site.build(catalog, root / "site", "sinikebe/tiny-world-releases")
            site = root / "site"
            old = site / "versions" / build_site.version_dir("old")
            engines = list((site / "engines").glob("*/index.wasm"))
            self.assertEqual(len(engines), 1)
            self.assertEqual(engines[0].read_bytes(), b"W" * 400)
            self.assertEqual((engines[0].parent / "index.js").read_text(), "engine")
            self.assertEqual((engines[0].parent / "index.audio.worklet.js").read_text(), "audio")
            self.assertFalse((site / "index.wasm").exists())
            self.assertFalse((old / "index.wasm").exists())
            self.assertEqual((site / "index.pck").read_text(), "new")
            self.assertEqual((old / "index.pck").read_text(), "old")
            for game in (site, old):
                contents = (game / "index.html").read_text()
                self.assertIn('"mainPack":"index.pck"', contents)
                self.assertIn('"executable":"' + build_site.os.path.relpath(
                    engines[0].with_suffix(""), game).replace(build_site.os.sep, "/") + '"', contents)

    def test_rejects_zip_traversal(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            web = root / "bad.zip"
            with ZipFile(web, "w") as archive:
                archive.writestr("index.html", "game")
                archive.writestr("../outside", "bad")
            with self.assertRaises(ValueError):
                build_site.extract_web(web, root / "site")


if __name__ == "__main__":
    unittest.main()
