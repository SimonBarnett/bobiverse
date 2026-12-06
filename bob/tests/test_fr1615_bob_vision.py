"""FR #1615: bob product VISION.md exists for MRB/UAT vision-first judgement."""
from __future__ import annotations

from pathlib import Path

BOB_ROOT = Path(__file__).resolve().parents[1]
VISION = BOB_ROOT / "VISION.md"


def test_bob_vision_md_exists():
    assert VISION.is_file(), f"missing {VISION} (FR #1615)"


def test_bob_vision_has_required_sections():
    text = VISION.read_text(encoding="utf-8")
    for heading in ("## Objective", "## Success", "## Shape", "## Architecture"):
        assert heading in text, f"missing {heading}"
    # FR #1615 required product surfaces
    lower = text.lower()
    for needle in (
        "inject",
        "one window",
        "shop",
        "cast iron",
        "harvest",
        "!bored",
        "relay",
        "harvest hold",  # FR #1611 / MRB #1619 nits: align with bob-worker BoredEmitter
    ):
        assert needle in lower, f"VISION.md must mention {needle!r}"


def test_bob_vision_utf8_no_bom():
    raw = VISION.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf"), "VISION.md must be UTF-8 without BOM"
    VISION.read_text(encoding="utf-8")  # round-trip


def test_bob_vision_pack_validates():
    import subprocess
    import sys

    # FR #8833: plan tools removed; use jeeves copy (same validator).
    repo = BOB_ROOT.parent
    validator = repo / "jeeves" / "tools" / "validate-vision-pack.py"
    mocks = BOB_ROOT / "mocks"
    if not validator.is_file():
        import pytest

        pytest.skip("validate-vision-pack.py not in tree (skills-visionary owns Plan)")
    r = subprocess.run(
        [sys.executable, str(validator), str(VISION), "--mocks-dir", str(mocks)],
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stdout + r.stderr


def test_bob_vision_s2_ear_owned_shop_seats_fr11372():
    """FR #11372 / #11364: S2 + Architecture document ear-owned shop seats (not tray CLI submenu)."""
    text = VISION.read_text(encoding="utf-8")
    assert "Tray **Agent**" not in text
    assert "ircBob" in text
    assert "Agents → bob-worker.exe --mode agent  (submenu: Automatic" not in text
    for name in ("Automatic", "Grok", "Cursor", "OpenCode"):
        assert name in text, name
    arch = text[text.index("## Architecture") :]
    assert "Agents → Plan" in arch or ("Plan" in arch and "Priority" in arch)
    tray_arch = arch.split("bob-worker.exe", 1)[0]
    assert "11393" in tray_arch
    assert "no Workers submenu" in tray_arch or "FR #11393" in tray_arch
    assert "11451" in tray_arch or "desktop-cli" in tray_arch.lower()
    assert "one console = one agent" in text
