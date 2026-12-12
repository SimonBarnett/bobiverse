"""MRB #13331 hostile pin: Jeeves net8 MEF vision pack paths and LOCKED acceptance."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VISION = ROOT / "jeeves" / "docs" / "feature-request-jeeves-net-mef-2026-12-05.md"
INDEX = ROOT / "jeeves" / "docs" / "fr-index-jeeves-net-mef-2026-12-05.md"
MOCKS = ROOT / "jeeves" / "docs" / "mocks" / "jeeves-net-mef"


def test_mrb13331_vision_pack_nssm_forbidden_locked():
    raw = VISION.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    assert "Why-not: NSSM is forbidden." in text
    assert "LOCKED" in text
    assert "jeeves/service/commands/<name>" in text


def test_mrb13331_fr_index_points_at_vision_doc():
    raw = INDEX.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    assert "jeeves/docs/feature-request-jeeves-net-mef-2026-12-05.md" in text
    assert "#13333" in text and "#13365" in text


def test_mrb13331_mock_stubs_no_product_ui():
    for name in ("home.html", "empty.html", "error.html"):
        p = MOCKS / name
        assert p.is_file(), name
        body = p.read_bytes().decode("utf-8")
        assert "<!DOCTYPE html>" in body
    home = (MOCKS / "home.html").read_text(encoding="utf-8")
    assert "No product UI" in home