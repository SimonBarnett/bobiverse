"""MRB #11292 hostile pin: Airc CS-08 cutover hide lesson in harvest SKILL.md."""
from __future__ import annotations

from pathlib import Path


def _skill_path() -> Path:
    return (
        Path(__file__).resolve().parents[1]
        / ".grok"
        / "skills"
        / "harvest"
        / "SKILL.md"
    )


def test_mrb11292_harvested_lessons_pins_cs08_cutover_hide_contiguous():
    raw = _skill_path().read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    idx = text.index("## Harvested lessons (intake)")
    nxt = text.find("\n## ", idx + 1)
    section = text[idx:] if nxt < 0 else text[idx:nxt]
    needle = (
        "Airc CS-08 cutover must dot-source common hide helper "
        "and invoke hide after Invoke-AircServiceControl RUNNING, not only in Install-Airc."
    )
    assert needle in section
    lines = [ln for ln in section.splitlines() if "CS-08 cutover" in ln]
    assert lines, "CS-08 cutover hide lesson missing"
    assert lines[0].lstrip().startswith("- "), f"orphan/splice: {lines[0]!r}"
    assert "hide helper" in lines[0]


def test_mrb11292_intake_anchor_before_eof():
    text = _skill_path().read_text(encoding="utf-8")
    assert "<!-- harvest-tip:intake-in_ens_168e51e73998 -->" in text
    assert text.index("in_ens_168e51e73998") < text.index("<!-- harvest-lessons-eof -->")
