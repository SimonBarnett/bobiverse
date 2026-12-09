"""FR #14199: opencode_seats under-count is report-only; monitor never Start-BobWorker."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MONITOR = ROOT / "jeeves" / ".grok" / "skills" / "bobiverse-jeeves-monitor" / "SKILL.md"
LOG = ROOT / "common" / "docs" / "skill-harvest-log.md"
MON_PY = ROOT / "jeeves" / "tools" / "monitor" / "opencode_seats.py"


def _utf8_no_bom(path: Path) -> str:
    raw = path.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf"), path
    return raw.decode("utf-8")


def test_fr14199_lesson_in_monitor_skill():
    text = _utf8_no_bom(MONITOR)
    assert "harvest-lesson #14199" in text
    assert "have=0 expect=2" in text
    assert "monitor never Start-BobWorker" in text
    assert "bobiverse product FR per calendar day" in text
    assert "at most one" in text
    assert "seen key" in text
    for twin in ("#14076", "#12038", "#10690", "#9377", "#9351"):
        assert twin in text
    playbook_start = text.index("## Harvested monitor playbook")
    assert text.index("OpenCode under-count report-only (harvest-lesson #14199") > playbook_start


def test_fr14199_product_finding_text_documents_never_start_worker():
    code = _utf8_no_bom(MON_PY)
    assert "monitor never Start-BobWorker" in code


def test_fr14199_skill_harvest_log():
    text = _utf8_no_bom(LOG)
    assert "#14199" in text
    assert "monitor never Start-BobWorker" in text
    assert "<<<<<<" not in text