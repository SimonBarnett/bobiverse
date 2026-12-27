"""FR #14524: monitor idle_seats missing-queue via-intake dedupes without explicit -DedupeKey."""
from __future__ import annotations

import hashlib
from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
TITLE = intake.MONITOR_IDLE_SEATS_MISSING_QUEUE_TITLE


def _stall_dedupe(fp: str) -> str:
    return hashlib.sha256(fp.encode("utf-8")).hexdigest()[:32]


def _body(ts: str) -> str:
    return (
        "1. What — monitor check idle_seats returned not ok. "
        "Fingerprint: local queue missing; live report unavailable/stale/incomplete\r\n"
        f"3. Evidence — {ts}. Check idle_seats.\r\n"
    )


def _process(home: Path, payload: dict, filer: intake.FakeGitHubFiler):
    return intake.process_intake(
        home,
        payload,
        filer=filer,
        rate=intake.RateLimiter(per_min=60),
        client_ip="127.0.0.1",
    )


def test_fr14524_stable_dedupe_key_matches_fingerprint_sha():
    dk = intake.derive_monitor_idle_seats_missing_queue_dedupe_key(TITLE, _body("x"))
    assert dk == _stall_dedupe(intake.IDLE_SEATS_MISSING_LOCAL_QUEUE_LIVE_UNUSABLE_FP)


def test_fr14524_second_cycle_comments_not_twins(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    first = _process(
        tmp_path,
        {
            "kind": "fr",
            "repo": REPO,
            "title": TITLE,
            "body": _body("2026-12-12 17:58 Europe/London"),
            "idempotency_key": "a",
        },
        filer,
    )
    assert first.body.get("action") == "filed"
    second = _process(
        tmp_path,
        {
            "kind": "fr",
            "repo": REPO,
            "title": TITLE,
            "body": _body("2026-12-13 00:07 Europe/London"),
            "idempotency_key": "b",
        },
        filer,
    )
    assert second.body.get("action") == "commented"
    assert second.body.get("number") == first.body["number"]
    assert len(filer.issues) == 1


def test_fr14524_healed_closed_receipt_files_fresh_not_reopen(tmp_path: Path):
    from unittest.mock import patch

    import idle_seats_missing_queue_receipt as ismqr

    filer = intake.FakeGitHubFiler()
    first = _process(
        tmp_path,
        {
            "kind": "fr",
            "repo": REPO,
            "title": TITLE,
            "body": _body("2026-12-12 17:58 Europe/London"),
            "idempotency_key": "heal-a",
        },
        filer,
    )
    assert first.body.get("action") == "filed"
    first_num = int(first.body["number"])
    filer.close_issue(REPO, first_num, "healed")
    with patch.object(ismqr, "missing_queue_monitor_healed", return_value=True):
        second = _process(
            tmp_path,
            {
                "kind": "fr",
                "repo": REPO,
                "title": TITLE,
                "body": _body("2026-12-13 00:07 Europe/London"),
                "idempotency_key": "heal-b",
            },
            filer,
        )
    assert second.body.get("action") == "filed_after_heal"
    assert int(second.body["number"]) != first_num
    assert filer.get_issue_state(REPO, first_num) == "closed"