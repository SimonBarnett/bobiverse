"""MRB #14901: pin heal-refile multi-class probe lesson before harvest-lessons-eof."""
from pathlib import Path

HARVEST = (
    Path(__file__).resolve().parents[2]
    / "common"
    / ".grok"
    / "skills"
    / "harvest"
    / "SKILL.md"
)
INTAKE = Path(__file__).resolve().parents[2] / "common" / "scripts" / "intake.py"

TIP = "<!-- harvest-tip:intake-in_e4b2d506ad3e460c -->"
NEEDLE = (
    "When heal-refile frozenset has multiple receipt classes, closed reopen and skip probes "
    "must be class-specific --- not idle_with_open_starve for missing-queue keepers."
)


def test_mrb14901_harvest_heal_refile_lesson_contiguous_before_eof():
    text = HARVEST.read_text(encoding="utf-8")
    assert not HARVEST.read_bytes().startswith(b"\xef\xbb\xbf")
    assert text.count(TIP) == 1
    eof = text.index("<!-- harvest-lessons-eof -->")
    idx = text.index(TIP)
    assert idx < eof
    window = text[idx : idx + max(420, len(NEEDLE) + 80)]
    assert NEEDLE in window


def test_mrb14901_intake_skip_probe_uses_class_specific_branches():
    text = INTAKE.read_text(encoding="utf-8")
    anchor = "def _maybe_skip_open_monitor_heal_receipt_intake("
    i = text.index(anchor)
    j = text.find("\ndef ", i + 1)
    chunk = text[i:j if j != -1 else None]
    assert 'rc == "monitor-idle-open-work"' in chunk
    assert 'rc == "monitor-idle-seats-missing-queue"' in chunk
    assert "monitor_idle_open_work_starve_still_active_for_intake" in chunk
    assert "default_probe_live_report_usable" in chunk