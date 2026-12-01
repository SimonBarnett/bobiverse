"""FR #10763: skill-sources lessons must be full text, not plain_harvest 240-char ellipsis."""

from __future__ import annotations

from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
LONG_TAIL = "x" * 200
FULL = (
    "Ops: stale BOB_SEAT_TARGET=2 ignored cloud-seats.disabled until #10731 merged; "
    "fix reorders cloud_seats_suppressed_detail and drops Start-Bob BOB_CLOUD_DISABLED clear. "
    "Playbook: kill-switch + Set-BobiverseSeatsOffEarLatch beats env pin; "
    "env pin only wins for empty-online cloud-only without kill marker."
)


def test_fr10763_skill_source_line_not_truncated():
    body = f"what: gap\nwhere: tray\n\nevidence: log\nfix: patch\n\n{FULL} {LONG_TAIL}"
    line = intake.skill_source_lesson_line("intake harvest: cloud seats", body)
    assert line.endswith(LONG_TAIL)
    assert not intake.harvest_lesson_line_ends_with_ellipsis(line)
    assert "..." not in line[-10:]


def test_fr10763_prefers_lessons_section_bullet():
    body = f"Lessons:\n- {FULL}\n"
    line = intake.skill_source_lesson_line("title", body)
    assert line == FULL


def test_fr10763_rejects_lessons_bullet_ending_with_ellipsis(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: truncated Lessons bullet",
            "body": "Lessons:\n- Agent pasted a chopped lesson ending with literal ellipsis...",
            "source": {"skill_book": "harvest", "agent": "test"},
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_lessontrunc10763")
    assert rec["state"] == "lesson_truncated_ellipsis"
    assert filer.prs == []


def test_fr10763_rejects_skill_source_line_ending_with_ellipsis(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: truncated lesson bullet",
            "body": "what: agent pasted a chopped lesson ending with literal ellipsis...",
            "source": {"skill_book": "harvest", "agent": "test"},
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_trunc10763")
    assert rec["state"] == "lesson_truncated_ellipsis"
    assert filer.prs == []


def test_fr10763_empty_harvest_writes_full_skill_source(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "intake harvest: cloud seats kill-switch",
            "body": (
                f"what: BOB_SEAT_TARGET ignored disabled\nwhere: Start-Bob.ps1\n\n{FULL}"
            ),
            "source": {"skill_book": "harvest", "agent": "test"},
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_full10763")
    assert rec["state"] == "filed"
    assert filer.prs
    pr = filer.prs[-1]
    content = next(f["content"] for f in pr["files"] if "skill-sources" in f["path"])
    assert FULL in content
    assert "..." not in content.rstrip()[-5:]