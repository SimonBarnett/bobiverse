"""FR #10717: plain_harvest_lesson_line prefers Lessons bullets and lesson: footer."""
from __future__ import annotations

import intake

_EXPECTED = (
    "cloud-seat skill MCP regressions are often install sync lag not missing code"
)


def test_fr10717_prefers_lessons_bullets_over_body_collapse():
    body = (
        "Session summary:\nlong anecdote about sync lag and install drift\n\n"
        "Lessons:\n- Prefer durable worktree paths\n"
        "- cloud-seat MCP lag is usually install sync not missing code\n"
    )
    line = intake.plain_harvest_lesson_line("harvest: sync", body)
    assert line == "Prefer durable worktree paths"


def test_fr10717_extracts_lesson_footer_from_intake_block():
    body = (
        "what: marchhare filed FR because ear_cloud_workers still used priority-catalog\n"
        "where: common/scripts/ear_cloud_workers.py\n"
        "evidence: install behind main\n"
        "fix: hotpatched from tip lesson: cloud-seat skill MCP regressions are "
        "often install sync lag not missing code\n"
        "---\n"
        "_via-intake id=`in_x` ts=`2026-11-30T06:05:15Z`_\n"
    )
    line = intake.plain_harvest_lesson_line("intake plain_harvest_lesson_line", body)
    assert _EXPECTED in line
    assert "marchhare filed FR" not in line


def test_fr10717_lesson_footer_wins_over_what_where_collapse():
    body = (
        "what: ignored anecdote\n"
        "where: intake.py\n"
        "evidence: PR truncated\n"
        f"fix: prefer extract first lesson: {_EXPECTED}\n"
    )
    line = intake.plain_harvest_lesson_line("harvest: tip", body)
    assert line == _EXPECTED


def test_fr10717_plain_line_still_falls_back_to_title():
    line = intake.plain_harvest_lesson_line("harvest: only title", "what:\nwhere:\n")
    assert "only title" in line or line == "harvest lesson"