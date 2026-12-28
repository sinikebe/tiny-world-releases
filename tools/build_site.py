#!/usr/bin/env python3
"""Build GitHub Pages from the latest public Web ZIP in each catalog branch."""

import argparse
import hashlib
import html
import json
from pathlib import Path, PurePosixPath
import re
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from zipfile import ZipFile


MAX_WEB_SIZE = 200 * 1024 * 1024
MAX_UNPACKED_SIZE = 512 * 1024 * 1024
MAX_FILES = 2000


def download_web(entry: dict, repo: str, target: Path) -> None:
    url = entry["web_url"]
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.netloc != "github.com" or not parsed.path.startswith(
        f"/{repo}/releases/download/"
    ):
        raise ValueError(f"Web asset URL is not a release of {repo}: {url}")
    expected = entry["web_sha256"]
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("Invalid Web asset SHA-256")
    target.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    size = 0
    with urlopen(Request(url, headers={"User-Agent": "tiny-world-pages"}), timeout=90) as response:
        with target.open("wb") as file:
            while chunk := response.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_WEB_SIZE:
                    raise ValueError("Web ZIP exceeds size limit")
                digest.update(chunk)
                file.write(chunk)
    if digest.hexdigest() != expected:
        raise ValueError(f"Web ZIP checksum mismatch for {url}")


def extract_web(archive_path: Path, destination: Path) -> None:
    with ZipFile(archive_path) as archive:
        infos = archive.infolist()
        if len(infos) > MAX_FILES or sum(info.file_size for info in infos) > MAX_UNPACKED_SIZE:
            raise ValueError("Web ZIP exceeds extraction limits")
        names = set()
        for info in infos:
            name = PurePosixPath(info.filename)
            if (name.is_absolute() or ".." in name.parts or "\\" in info.filename
                    or info.filename in names or (info.external_attr >> 16) & 0o170000 == 0o120000):
                raise ValueError(f"Unsafe Web ZIP member: {info.filename}")
            names.add(info.filename)
        if "index.html" not in names:
            raise ValueError("Web ZIP has no index.html")
        archive.extractall(destination)


def page(body: str, title: str) -> str:
    return ("<!doctype html><html lang='fr'><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width, initial-scale=1'>"
            f"<title>{html.escape(title)}</title><body>"
            f"<main>{body}</main></body></html>\n")


def build(catalog_path: Path, output: Path, repo: str) -> None:
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    if catalog.get("schema") != 1 or not isinstance(catalog.get("branches"), dict):
        raise ValueError("Invalid Builds catalog")
    output.mkdir(parents=True, exist_ok=True)
    (output / ".nojekyll").touch()
    links = []
    for branch, entries in catalog["branches"].items():
        if not isinstance(entries, list):
            raise ValueError(f"Invalid branch entries: {branch}")
        latest = next((entry for entry in entries if "web_url" in entry), None)
        if latest is None:
            continue
        if branch == "main":
            location = output
            href = "./"
        else:
            identity = latest.get("branch_id")
            if not isinstance(identity, str) or not re.fullmatch(r"b-[a-z0-9._-]+-[0-9a-f]{10}", identity):
                raise ValueError(f"Invalid branch ID for {branch}")
            location = output / "branches" / identity
            href = f"branches/{identity}/"
        archive = output.parent / f"web-{len(links)}.zip"
        try:
            download_web(latest, repo, archive)
            extract_web(archive, location)
        finally:
            archive.unlink(missing_ok=True)
        links.append((branch, href, latest["tag"]))
    if not (output / "index.html").exists():
        (output / "index.html").write_text(page(
            "<h1>Tiny World</h1><p>Le build Web de main sera disponible après la prochaine publication.</p>"
            "<p><a href='builds.html'>Voir les builds</a></p>", "Tiny World"), encoding="utf-8")
    items = "".join(
        f"<li><a href='{html.escape(href, quote=True)}'>{html.escape(branch)}</a>"
        f" — {html.escape(tag)}</li>" for branch, href, tag in links
    )
    (output / "builds.html").write_text(page(
        "<h1>Builds Web de Tiny World</h1><ul>" + items + "</ul>",
        "Builds Web — Tiny World"), encoding="utf-8")
    print(f"Built Pages with {len(links)} Web stream(s).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--catalog", type=Path, default=Path("catalog.json"))
    parser.add_argument("--output", type=Path, default=Path("_site"))
    parser.add_argument("--repo", required=True)
    args = parser.parse_args()
    build(args.catalog, args.output, args.repo)
