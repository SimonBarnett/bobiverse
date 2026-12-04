"""FR #12029: do not start JeevesAgent on a root with no AGENTS.md."""
from __future__ import annotations

from repo_layout import REPO

WATCH = REPO / "bob" / "tray" / "tools" / "Watch-BobTray.ps1"


def _jeeves_fn() -> str:
    ps = WATCH.read_text(encoding="utf-8-sig")
    return ps.split("function Start-BobTrayJeevesExe {", 1)[1].split(
        "function Start-BobTrayPlanExe {", 1
    )[0]


def test_missing_agents_md_refuses_before_start() -> None:
    fn = _jeeves_fn()
    assert "FR #12029" in fn
    assert "agents-md-missing" in fn
    assert "mklink /J" in fn
    assert fn.index("agents-md-missing") < fn.index("Start-Process")
