"""MRB #10848: FR #10622 startworker queue purge harvest lesson in harvest/SKILL.md."""
from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
INTAKE = "harvest-tip:intake-in_ens_566684a7e482"
NEEDLE = (
    "Invoke-BobTrayStartWorkerQueue: purge stale kind=auto/empty-/undercap- reqs at tick start; "
    "intake only on direct Start-BobTrayWorkerExe/recycle refuse."
)


def test_mrb10848_harvest_lesson_tip_present_utf8_no_bom():
    raw = SKILL.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    assert INTAKE in text
    assert NEEDLE in text
    idx = text.index(NEEDLE)
    assert idx < text.index("<!-- harvest-lessons-eof -->")


def test_mrb10848_lesson_matches_main_startworker_fr10622():
    """Lesson documents product behaviour landed on main (FR #10622)."""
    proc = subprocess.run(
        [
            "git",
            "show",
            "origin/main:bob/tray/tools/BobTrayStartWorker.ps1",
        ],
        cwd=ROOT,
        capture_output=True,
        check=True,
    )
    ps1 = proc.stdout.decode("utf-8", errors="replace")
    assert "FR #10622: purge stale auto req" in ps1
    assert "refuse without intake" in ps1
    assert "Start-BobTrayWorkerExe" in ps1