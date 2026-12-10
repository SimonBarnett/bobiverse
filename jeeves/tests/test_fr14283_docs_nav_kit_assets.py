"""FR #14283: Bob/Jeeves docs headers reference nav and GitHub icon assets in the kit."""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import jeeves_webhooks_ci as kit
from repo_layout import REPO

WWW = REPO / "jeeves" / "www" / "irc-ntsa"
DOC_PAGES = (
    WWW / "docs" / "bob" / "index.html",
    WWW / "docs" / "jeeves" / "index.html",
)

REQUIRED_WWW_ASSETS = (
    "assets/nav/home.svg",
    "assets/nav/downloads.svg",
    "assets/agents/github-mark.png",
)


def _refs_from_pages() -> set[str]:
    out: set[str] = set()
    for page in DOC_PAGES:
        text = page.read_text(encoding="utf-8")
        for ref in kit.extract_local_refs(text):
            if ref.startswith("/"):
                rel = ref.lstrip("/")
            else:
                rel = (page.relative_to(WWW).parent / ref).as_posix()
            rel = rel.replace("\\", "/")
            if rel.startswith("assets/"):
                out.add(rel)
    return out


def test_fr14283_docs_nav_asset_sources_exist():
    refs = _refs_from_pages()
    assert "assets/nav/home.svg" in refs
    assert "assets/nav/downloads.svg" in refs
    assert "assets/agents/github-mark.png" in refs
    for rel in REQUIRED_WWW_ASSETS:
        path = WWW / rel
        assert path.is_file(), rel
        assert path.stat().st_size > 0, rel


def test_fr14283_site_kit_resolves_docs_nav_assets(tmp_path: Path):
    out = tmp_path / "kit"
    installer = REPO / "jeeves" / "scripts" / "Install-BobWebhooks.ps1"
    kit.write_site_kit(WWW, installer, out, "test-fr14283", repo=REPO)
    kit.verify_site_kit(out)
    data = json.loads((out / "MANIFEST.json").read_text(encoding="utf-8"))
    paths = {e["path"] for e in data["files"]}
    for rel in REQUIRED_WWW_ASSETS:
        kit_rel = "www/" + rel
        assert kit_rel in paths
        on_disk = out / kit_rel
        assert on_disk.is_file()
        digest = hashlib.sha256(on_disk.read_bytes()).hexdigest()
        assert digest == next(e["sha256"] for e in data["files"] if e["path"] == kit_rel)