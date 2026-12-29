#!/usr/bin/env python3
"""Build GitHub Pages from all public Web ZIPs in the catalog."""

import argparse
import hashlib
import html
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen
from zipfile import ZipFile


MAX_WEB_SIZE = 200 * 1024 * 1024
MAX_UNPACKED_SIZE = 512 * 1024 * 1024
MAX_FILES = 2000
MAX_SITE_SIZE = 900 * 1024 * 1024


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


def extract_web(archive_path: Path, destination: Path) -> int:
    with ZipFile(archive_path) as archive:
        infos = archive.infolist()
        size = sum(info.file_size for info in infos)
        if len(infos) > MAX_FILES or size > MAX_UNPACKED_SIZE:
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
        return size


def version_dir(tag: str) -> str:
    """Stable URL component, independent of branch and release tag spelling."""
    return "v-" + hashlib.sha256(tag.encode("utf-8")).hexdigest()[:16]


def add_build_link(game: Path, site: Path, branch: str, tag: str) -> None:
    """Keep the selector reachable from old Web exports as well as new ones."""
    relative = os.path.relpath(site / "builds.html", game).replace(os.sep, "/")
    href = relative + "?" + urlencode({"branch": branch, "tag": tag})
    link = ("<a id='tiny-world-builds' href='" + html.escape(href, quote=True) + "' "
            "style='position:fixed;right:12px;top:12px;z-index:2147483647;"
            "padding:9px 13px;border-radius:9px;background:#102e2a;color:#e8fff3;"
            "font:600 14px system-ui,sans-serif;text-decoration:none;"
            "box-shadow:0 2px 12px #0008'>Versions Web</a>")
    index = game / "index.html"
    contents = index.read_text(encoding="utf-8")
    if "id='tiny-world-builds'" in contents:
        raise ValueError("Web export already contains the Pages build selector")
    contents, count = re.subn(r"</body\s*>", lambda match: link + match.group(),
                              contents, count=1, flags=re.IGNORECASE)
    if not count:
        contents += link
    index.write_text(contents, encoding="utf-8")


def share_engine(game: Path, site: Path) -> int:
    """Keep one copy of each Godot engine while each build keeps its own pack."""
    index = game / "index.html"
    wasm = game / "index.wasm"
    javascript = game / "index.js"
    if not wasm.is_file() or not javascript.is_file():
        return 0
    contents = index.read_text(encoding="utf-8")
    match = re.search(
        r"(?m)^(?P<prefix>[ \t]*const GODOT_CONFIG = )(?P<config>\{[^\n]*\})(?P<suffix>;[ \t]*)$",
        contents,
    )
    if not match:
        return 0
    config = json.loads(match["config"])
    sizes = config.get("fileSizes")
    if config.get("executable") != "index" or not isinstance(sizes, dict) or "index.wasm" not in sizes:
        return 0
    shared = [wasm]
    for name in ("index.audio.worklet.js", "index.audio.position.worklet.js", "index.side.wasm"):
        worklet = game / name
        if worklet.is_file():
            shared.append(worklet)
    digest = hashlib.sha256()
    for source in [javascript, *shared]:
        digest.update(source.name.encode("utf-8"))
        with source.open("rb") as file:
            while chunk := file.read(1024 * 1024):
                digest.update(chunk)
    engine = site / "engines" / digest.hexdigest()
    saved = sum(source.stat().st_size for source in shared) if engine.exists() else 0
    engine.mkdir(parents=True, exist_ok=True)
    # Emscripten can resolve a worker script relative to its WASM base path.
    engine_javascript = engine / "index.js"
    if not engine_javascript.exists():
        shutil.copy2(javascript, engine_javascript)
    for source in shared:
        destination = engine / source.name
        if destination.exists():
            source.unlink()
        else:
            shutil.move(source, destination)
    executable = os.path.relpath(engine / "index", game).replace(os.sep, "/")
    config["executable"] = executable
    config["mainPack"] = "index.pck"
    sizes[executable + ".wasm"] = sizes.pop("index.wasm")
    contents = (contents[:match.start()] + match["prefix"] + json.dumps(config, separators=(",", ":"))
                + match["suffix"] + contents[match.end():])
    index.write_text(contents, encoding="utf-8")
    return saved


def page(body: str, title: str) -> str:
    return ("<!doctype html><html lang='fr'><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width, initial-scale=1'>"
            f"<title>{html.escape(title)}</title>"
            "<style>body{margin:0;background:#091c19;color:#edf8f1;font:16px system-ui,sans-serif}"
            "main{max-width:780px;margin:auto;padding:28px 20px 60px}"
            "a{color:#8eebc7}h1{font-size:2rem}h2{margin-top:30px}"
            "li{margin:8px 0;padding:12px;border:1px solid #426459;border-radius:10px;list-style:none}"
            "ul{padding:0}small{color:#aac9bc}a[aria-current=page]{font-weight:700;color:#fff}"
            "</style><body>"
            f"<main>{body}</main></body></html>\n")


def build(catalog_path: Path, output: Path, repo: str) -> None:
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    if catalog.get("schema") != 1 or not isinstance(catalog.get("branches"), dict):
        raise ValueError("Invalid Builds catalog")
    output.mkdir(parents=True, exist_ok=True)
    (output / ".nojekyll").touch()
    groups = []
    branch_ids = set()
    size = 0
    for branch, entries in catalog["branches"].items():
        if not isinstance(entries, list):
            raise ValueError(f"Invalid branch entries: {branch}")
        web_entries = [entry for entry in entries if isinstance(entry, dict) and "web_url" in entry]
        if not web_entries:
            continue
        latest = web_entries[0]
        if branch == "main":
            base = output
            base_href = "./"
        else:
            identity = latest.get("branch_id")
            if not isinstance(identity, str) or not re.fullmatch(r"b-[a-z0-9._-]+-[0-9a-f]{10}", identity):
                raise ValueError(f"Invalid branch ID for {branch}")
            if identity in branch_ids:
                raise ValueError(f"Duplicate branch ID: {identity}")
            branch_ids.add(identity)
            base = output / "branches" / identity
            base_href = f"branches/{identity}/"
        links = []
        seen = set()
        for number, entry in enumerate(web_entries):
            tag = entry["tag"]
            if not isinstance(tag, str) or not tag or tag in seen:
                raise ValueError(f"Invalid or duplicate Web tag for {branch}: {tag}")
            seen.add(tag)
            if branch != "main" and entry.get("branch_id") != identity:
                raise ValueError(f"Branch ID changed within {branch}")
            suffix = "versions/" + version_dir(tag) + "/"
            location = base if number == 0 else base / suffix
            href = base_href if number == 0 else base_href + suffix
            archive = output.parent / f"web-{len(groups)}-{number}.zip"
            try:
                download_web(entry, repo, archive)
                size += extract_web(archive, location) - share_engine(location, output)
                if size > MAX_SITE_SIZE:
                    raise ValueError("Web builds exceed the Pages site size limit")
                add_build_link(location, output, branch, tag)
            finally:
                archive.unlink(missing_ok=True)
            links.append((entry, href, number == 0))
        groups.append((branch, links))
    if not (output / "index.html").exists():
        (output / "index.html").write_text(page(
            "<h1>Tiny World</h1><p>Le build Web de main sera disponible après la prochaine publication.</p>"
            "<p><a href='builds.html'>Voir les builds</a></p>", "Tiny World"), encoding="utf-8")
    items = []
    for branch, links in groups:
        rows = "".join(
            "<li><a data-branch='" + html.escape(branch, quote=True) + "' data-tag='"
            + html.escape(entry["tag"], quote=True) + "' href='" + html.escape(href, quote=True)
            + "'>" + html.escape(entry["tag"]) + "</a>"
            + (" <small>· dernière version</small>" if is_latest else "")
            + "</li>" for entry, href, is_latest in links)
        items.append("<section><h2>" + html.escape(branch) + "</h2><ul>" + rows + "</ul></section>")
    marker = ("<script>const q=new URLSearchParams(location.search);"
              "for(const a of document.querySelectorAll('a[data-branch][data-tag]')){"
              "if(a.dataset.branch===q.get('branch')&&a.dataset.tag===q.get('tag')){"
              "a.setAttribute('aria-current','page');a.insertAdjacentText('afterend',' · version en cours');"
              "}}</script>")
    (output / "builds.html").write_text(page(
        "<h1>Versions Web de Tiny World</h1><p>Choisissez une version jouable de main "
        "ou d'une branche active. Une ancienne version peut ne pas lire les sauvegardes "
        "créées par une plus récente.</p>" + "".join(items) + marker,
        "Builds Web — Tiny World"), encoding="utf-8")
    print(f"Built Pages with {sum(len(links) for _, links in groups)} Web build(s) "
          f"across {len(groups)} stream(s).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--catalog", type=Path, default=Path("catalog.json"))
    parser.add_argument("--output", type=Path, default=Path("_site"))
    parser.add_argument("--repo", required=True)
    args = parser.parse_args()
    build(args.catalog, args.output, args.repo)
