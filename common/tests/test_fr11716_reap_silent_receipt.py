"""FR #11716: reap: silent watchdog receipts skip FR and auto-close."""
from __future__ import annotations

import gitclaim
import reap_silent_receipt as rsr


def test_reap_silent_title_is_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(
            title="reap: silent 17368 (marchhare)",
            labels=("via-intake",),
            body="what: silent process reaped by running watchdog (FR #10487)",
        )
        == "silent_reap_receipt"
    )


def test_real_fr_title_stays_offerable():
    assert (
        gitclaim.issue_skip_fr_reason(
            title="FR: skip reap silent intake as FR",
            labels=("feature-request",),
        )
        is None
    )


def test_reap_silent_close_comment_cites_start_bob_fix():
    assert "pull/11989" in rsr.CLOSE_COMMENT
    assert "pull/11994" in rsr.CLOSE_COMMENT
    assert "FR #12017" in rsr.CLOSE_COMMENT or "#12045" in rsr.CLOSE_COMMENT
    assert "FR #12057" in rsr.CLOSE_COMMENT
    assert "FR #12062" in rsr.CLOSE_COMMENT
    assert "Start-Bob heartbeat" in rsr.CLOSE_COMMENT
    assert "FR #12061" in rsr.CLOSE_COMMENT
    assert "FR #12069" in rsr.CLOSE_COMMENT
    assert "FR #12060" in rsr.CLOSE_COMMENT
    assert "FR #12072" in rsr.CLOSE_COMMENT
    assert "FR #12091" in rsr.CLOSE_COMMENT
    assert "FR #12106" in rsr.CLOSE_COMMENT
    assert "FR #12109" in rsr.CLOSE_COMMENT
    assert "FR #12107" in rsr.CLOSE_COMMENT
    assert "FR #12104" in rsr.CLOSE_COMMENT
    assert "FR #12122" in rsr.CLOSE_COMMENT
    assert "FR #12126" in rsr.CLOSE_COMMENT
    assert "FR #12130" in rsr.CLOSE_COMMENT
    assert "FR #12136" in rsr.CLOSE_COMMENT
    assert "12115" in rsr.CLOSE_COMMENT
    assert "FR #12144" in rsr.CLOSE_COMMENT
    assert "FR #12146" in rsr.CLOSE_COMMENT
    assert "FR #12250" in rsr.CLOSE_COMMENT
    assert "FR #12236" in rsr.CLOSE_COMMENT
    assert "FR #12303" in rsr.CLOSE_COMMENT
    assert "FR #12324" in rsr.CLOSE_COMMENT
    assert "FR #12322" in rsr.CLOSE_COMMENT
    assert "FR #12507" in rsr.CLOSE_COMMENT
    assert "FR #12597" in rsr.CLOSE_COMMENT
    assert "FR #12651" in rsr.CLOSE_COMMENT
    assert "FR #12506" in rsr.CLOSE_COMMENT
    assert "FR #12647" in rsr.CLOSE_COMMENT
    assert "FR #12655" in rsr.CLOSE_COMMENT
    assert "FR #12368" in rsr.CLOSE_COMMENT
    assert "FR #12333" in rsr.CLOSE_COMMENT
    assert "FR #12153" in rsr.CLOSE_COMMENT
    assert "pull/11676" in rsr.CLOSE_COMMENT
    assert "FR #12789" in rsr.CLOSE_COMMENT
    assert "FR #12791" in rsr.CLOSE_COMMENT
    assert "FR #12799" in rsr.CLOSE_COMMENT
    assert "FR #12836" in rsr.CLOSE_COMMENT
    assert "FR #12798" in rsr.CLOSE_COMMENT


def test_reconcile_keeps_single_open_reap_keeper():
    closed: list[tuple[str, int, str]] = []

    def close_issue(repo: str, number: int, comment: str) -> None:
        closed.append((repo, int(number), comment))

    issues = [
        {
            "repo": rsr.REAP_SILENT_REPO,
            "number": 11716,
            "title": "reap: silent 17368 (marchhare)",
            "state": "open",
            "body": "_via-intake FR=#10487 silent-process-watchdog_",
        },
        {
            "repo": rsr.REAP_SILENT_REPO,
            "number": 99,
            "title": "FR: real work",
            "state": "open",
            "body": "",
        },
    ]

    out = rsr.reconcile_open_reap_receipts(
        list_open=lambda _repo: issues,
        close_issue=close_issue,
    )
    assert closed == []
    assert any(r.get("action") == "skipped_keeper" and r.get("number") == 11716 for r in out)