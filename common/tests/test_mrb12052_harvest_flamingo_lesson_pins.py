"""MRB #12052: harvest tips in_a9be52b7c2cc4712 + in_ens_48ece12de619 (flamingo intake)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

LESSONS = [
    (
        "<!-- harvest-tip:intake-in_ens_48ece12de619 -->",
        "Agent-host background shells die ~230s even with heartbeats",
        "Start-Process detached sleeper + short poller for monitor-start cadence",
    ),
    (
        "<!-- harvest-tip:intake-in_a9be52b7c2cc4712 -->",
        "After Build-BobDialogs in Sync-BobiverseFromRepo, ForceNew tray",
        "SkipTidy, SkipServiceRestart",
    ),
]


def test_mrb12052_harvest_flamingo_lessons_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count("<!-- harvest-lessons-eof -->") == 1
    positions = []
    for tip, needle_a, needle_b in LESSONS:
        assert text.count(tip) == 1
        start = text.index(tip)
        assert start < eof
        window = text[start : start + 420]
        assert needle_a in window
        assert needle_b in window
        positions.append(start)
    assert positions == sorted(positions)
    sync = (ROOT / "scripts" / "Sync-BobiverseFromRepo.ps1").read_text(encoding="utf-8-sig")
    assert "Build-BobDialogs.ps1" in sync
    assert "FR #9199" in sync or "Remove-BobTrayLiveExeWhileParked" in sync