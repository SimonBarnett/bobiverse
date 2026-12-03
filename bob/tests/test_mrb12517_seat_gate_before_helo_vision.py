"""Hostile pin: park seat-gate-before-HELO vision (MRB #12517 / PR #12517)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

BOB = Path(__file__).resolve().parents[1]
THEME = BOB / "docs" / "feature-request-seat-gate-before-helo-2026-12-02.md"
INDEX = BOB / "docs" / "fr-index-seat-gate-before-helo-2026-12-02.md"
CHILDREN = (
    BOB / "docs" / "feature-request-seat-gate-agent-exe-2026-12-02.md",
    BOB / "docs" / "feature-request-seat-gate-copilot-2026-12-02.md",
    BOB / "docs" / "feature-request-seat-nick-cursor-2026-12-02.md",
)
MOCKS = BOB / "docs" / "mocks" / "seat-gate-before-helo"
VALIDATOR = BOB.parent / "jeeves" / "tools" / "validate-vision-pack.py"


def _park_paths() -> list[Path]:
    return [THEME, INDEX, *CHILDREN, *MOCKS.glob("*.html")]


def test_mrb12517_theme_locked_and_child_refs() -> None:
    text = THEME.read_text(encoding="utf-8")
    assert "LOCKED" in text
    assert "No Airc console" in text or "No Airc" in text
    for sid in ("S1", "S2", "S3", "S4"):
        assert f"| {sid} |" in text, sid
    assert "#12512" in INDEX.read_text(encoding="utf-8")
    assert "#12513" in INDEX.read_text(encoding="utf-8")
    assert "#12514" in INDEX.read_text(encoding="utf-8")


def test_mrb12517_park_docs_utf8_no_bom_no_closes() -> None:
    for path in _park_paths():
        raw = path.read_bytes()
        assert not raw.startswith(b"\xef\xbb\xbf"), path
        text = raw.decode("utf-8")
        assert "\ufffd" not in text, path
        for line in text.splitlines():
            assert not line.strip().startswith("Closes "), path


def test_mrb12517_children_depend_on_digest() -> None:
    for path in CHILDREN:
        body = path.read_text(encoding="utf-8")
        assert "Depends-on: #12511" in body, path.name


def test_mrb12517_mocks_home_empty_error() -> None:
    for name in ("home.html", "empty.html", "error.html"):
        p = MOCKS / name
        assert p.is_file(), name
        assert "No product UI" in p.read_text(encoding="utf-8")


def test_mrb12517_validate_vision_pack_all_packs() -> None:
    if not VALIDATOR.is_file():
        pytest.skip("validate-vision-pack.py missing")
    for pack in (THEME, *CHILDREN):
        r = subprocess.run(
            [sys.executable, str(VALIDATOR), str(pack), "--mocks-dir", str(MOCKS)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert r.returncode == 0, f"{pack.name}: {r.stderr}{r.stdout}"