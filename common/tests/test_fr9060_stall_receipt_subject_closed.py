"""FR #9060: close bobiverse stall receipts when the subject queue row issue closed."""
from __future__ import annotations

import stall_receipt_resolved as sr


def test_parse_stall_evidence_row_from_json_block():
    body = """<!-- stall-fp:stall:all-gave-up:SimonBarnett/skills-visionary#176 -->
fingerprint=`stall:all-gave-up:SimonBarnett/skills-visionary#176`

## Evidence
```json
{
  "row": "SimonBarnett/skills-visionary#176",
  "giveup_seats": ["marchhare-1"]
}
```
"""
    assert sr.parse_stall_subject_row(body) == "SimonBarnett/skills-visionary#176"


def test_parse_stall_evidence_row_from_legacy_key_line():
    body = "detector=`all-gave-up` key=`SimonBarnett/skills-visionary#176`\n"
    assert sr.parse_stall_subject_row(body) == "SimonBarnett/skills-visionary#176"


def test_stall_receipt_matches_subject_row():
    stall = {
        "title": "stall:all-gave-up:SimonBarnett/skills-visionary#176",
        "body": '## Evidence\n```json\n{"row": "SimonBarnett/skills-visionary#176"}\n```\n',
        "state": "open",
    }
    assert sr.stall_receipt_refs_subject(stall, "SimonBarnett/skills-visionary", 176)


def test_maybe_close_stall_on_subject_close():
    closed: list[tuple[str, int, str]] = []

    def close_issue(repo: str, number: int, comment: str) -> None:
        closed.append((repo, int(number), comment))

    stalls = [
        {
            "number": 9060,
            "title": "stall:all-gave-up:SimonBarnett/skills-visionary#176",
            "state": "open",
            "body": (
                '## Evidence\n```json\n{"row": "SimonBarnett/skills-visionary#176"}\n```\n'
            ),
        },
        {
            "number": 9000,
            "title": "stall:all-gave-up:SimonBarnett/bobiverse",
            "state": "open",
            "body": '## Evidence\n```json\n{"row": "SimonBarnett/bobiverse#1"}\n```\n',
        },
    ]

    results = sr.on_subject_issue_closed(
        "SimonBarnett/skills-visionary",
        176,
        list_open_stall_issues=lambda _repo: list(stalls),
        close_issue=close_issue,
    )
    assert len(closed) == 1
    assert closed[0][0] == "SimonBarnett/bobiverse"
    assert closed[0][1] == 9060
    assert "skills-visionary#176" in closed[0][2]
    assert results[0]["action"] == "closed"


def test_skips_stall_already_closed():
    stalls = [
        {
            "number": 9060,
            "title": "stall:all-gave-up:x",
            "state": "closed",
            "body": '{"row": "SimonBarnett/skills-visionary#176"}',
        },
    ]
    closed: list[int] = []

    def close_issue(repo: str, number: int, comment: str) -> None:
        closed.append(number)

    results = sr.on_subject_issue_closed(
        "SimonBarnett/skills-visionary",
        176,
        list_open_stall_issues=lambda _repo: list(stalls),
        close_issue=close_issue,
    )
    assert not closed
    assert results[0]["action"] == "skipped_already_closed"