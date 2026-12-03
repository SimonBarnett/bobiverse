"""FR #12024: Agents > Jeeves must pass --root J:\\ only (not --install-root / --model)."""
from pathlib import Path

from repo_layout import REPO

WATCH = REPO / "bob" / "tray" / "tools" / "Watch-BobTray.ps1"
TRAY = REPO / "bob" / "tray" / "dialogs" / "BobTray.cs"
COMMON = REPO / "common" / "scripts" / "Bobiverse-Common.ps1"


def _jeeves_fn_ps() -> str:
    ps = WATCH.read_text(encoding="utf-8-sig")
    return ps.split("function Start-BobTrayJeevesExe {", 1)[1].split(
        "function Start-BobTrayPlanExe {", 1
    )[0]


def test_watch_jeeves_argv_root_j_only():
    fn = _jeeves_fn_ps()
    assert "'--root', $jeevesRoot" in fn or "@('--root', $jeevesRoot)" in fn
    assert "J:\\" in fn
    assert "'--install-root'" not in fn
    assert "'--model'" not in fn and '"--model"' not in fn
    assert "JEEVES_AGENT_ROOT" in fn


def test_compiled_jeeves_argv_root_j():
    src = TRAY.read_text(encoding="utf-8-sig")
    block = src.split("void StartJeevesExe()", 1)[1].split("string PlanFuelPath()", 1)[0]
    assert "FR #12024" in block or '--root " + jeevesRoot' in block
    assert "jeeves-agent" not in block
    assert "JEEVES_AGENT_ROOT" in block


def test_start_menu_jeeves_passes_root_j():
    text = COMMON.read_text(encoding="utf-8")
    anchor = text.find("$jeevesExe = Join-Path $InstallRoot 'vendor\\jeeves\\JeevesAgent.exe'")
    assert anchor >= 0
    chunk = text[anchor : anchor + 400]
    assert "jeevesRoot = 'J:\\'" in chunk
    line = next((ln for ln in text.splitlines() if "Add-Spec 'Jeeves'" in ln), "")
    assert line, "Jeeves Add-Spec missing"
    assert "--root" in line and "$jeevesRoot" in line