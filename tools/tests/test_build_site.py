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
            self.assertEqual((root / "site" / "index.html").read_text(), "game")
            self.assertEqual((root / "site" / "branches" / "b-test-0123456789" / "index.html").read_text(), "game")
            self.assertIn("feature/test", (root / "site" / "builds.html").read_text())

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
