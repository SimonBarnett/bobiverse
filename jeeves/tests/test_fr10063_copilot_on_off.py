"""FR #10063 / #11363: chair handoff flag; ``!copilot`` is ear-owned (not Jeeves)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "common" / "scripts"))

import focus_ignore as fi  # noqa: E402


def test_handoff_flag_on_off(tmp_path: Path):
    assert fi.copilot_handoff_allowed(tmp_path) is True
    fi.set_copilot_enabled(tmp_path, False)
    assert fi.copilot_handoff_allowed(tmp_path) is False
    fi.set_copilot_enabled(tmp_path, True)
    assert fi.copilot_handoff_allowed(tmp_path) is True


def test_jeeves_does_not_dispatch_copilot(tmp_path: Path):
    assert fi.dispatch(tmp_path, "simon", "simon", "!copilot", ops=True) is None
    assert fi.dispatch(tmp_path, "simon", "simon", "!copilot off", ops=True) is None
    assert fi.dispatch(tmp_path, "simon", "simon", "!copilot on", ops=True) is None
    assert not fi.is_focus_family("!copilot")
    assert not fi.is_focus_family("!copilot on")
    assert not fi.is_focus_family("!copilot OFF")