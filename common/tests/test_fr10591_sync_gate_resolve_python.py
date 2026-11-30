"""FR #10591: sync_frozen_ear_compose_gate via Resolve-BobiversePython under LocalSystem."""
from __future__ import annotations

from repo_layout import ROOT

SYNC = ROOT / "common" / "scripts" / "Sync-BobiverseFromRepo.ps1"
COMMON = ROOT / "common" / "scripts" / "Bobiverse-Common.ps1"


def test_sync_gate_uses_resolve_bobiverse_python_not_bare_python():
    text = SYNC.read_text(encoding="utf-8")
    assert "sync_frozen_ear_compose_gate.py" in text
    assert "Resolve-BobiversePython -InstallRoot $InstallRoot -AllowMissing" in text
    assert "sync-skip-frozen-ear-scripts gate python missing" in text
    assert "& python $gatePy" not in text
    assert "FR #10591" in text


def test_resolve_python_honours_install_scripts_python_cmd():
    text = COMMON.read_text(encoding="utf-8")
    idx = text.index("function Resolve-BobiversePython")
    body = text[idx : idx + 2500]
    assert "scripts\\python.cmd" in body
    assert "FR #10591" in body