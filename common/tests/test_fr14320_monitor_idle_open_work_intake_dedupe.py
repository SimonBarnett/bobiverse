"""FR #14320: monitor idle_with_open_work via-intake dedupes without explicit -DedupeKey."""
from __future__ import annotations

import hashlib
from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
TITLE = intake.MONITOR_IDLE_OPEN_WORK_TITLE


def _stall_dedupe(fp: str) -> str:
    return hashlib.sha256(fp.encode("utf-8")).hexdigest()[:32]


def _body(ts: str) -> str:
    return (
        "1. What — monitor check idle_seats returned not ok. "
        "Fingerprint: idle_with_open_work\r\n"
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


def test_fr14320_stable_dedupe_key_matches_fingerprint_sha():
    dk = intake.derive_monitor_idle_open_work_dedupe_key(TITLE, _body("x"))
    assert dk == _stall_dedupe(intake.IDLE_WITH_OPEN_WORK_FP)


def test_fr14320_second_cycle_skips_open_keeper_not_twins(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    first = _process(
        tmp_path,
        {
            "kind": "fr",
            "repo": REPO,
            "title": TITLE,
            "body": _body("2026-12-09 00:03 Europe/London"),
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
            "body": _body("2026-12-11 00:07 Europe/London"),
            "idempotency_key": "b",
        },
        filer,
    )
    assert second.body.get("action") == "skipped_open_monitor_receipt"
    assert second.body.get("number") == first.body["number"]
    assert len(filer.issues) == 1


def test_fr14142_healed_closed_receipt_files_fresh_not_reopen(tmp_path: Path):
    """After chair heal closes the keeper, a new starve cycle files fresh (no reopen)."""
    from unittest.mock import patch

    filer = intake.FakeGitHubFiler()
    first = _process(
        tmp_path,
        {
            "kind": "fr",
            "repo": REPO,
            "title": TITLE,
            "body": _body("2026-12-09 00:03 Europe/London"),
            "idempotency_key": "heal-a",
        },
        filer,
    )
    assert first.body.get("action") == "filed"
    first_num = int(first.body["number"])
    filer.close_issue(REPO, first_num, "healed")
    with patch.object(
        intake, "monitor_idle_open_work_starve_still_active_for_intake", return_value=False
    ):
        second = _process(
            tmp_path,
            {
                "kind": "fr",
                "repo": REPO,
                "title": TITLE,
                "body": _body("2026-12-12 00:02 Europe/London"),
                "idempotency_key": "heal-b",
            },
            filer,
        )
    assert second.body.get("action") == "filed_after_heal"
    assert int(second.body["number"]) != first_num
    assert filer.get_issue_state(REPO, first_num) == "closed"
    assert len(filer.issues) == 2


def test_fr14320_receipt_class_rolls_to_same_open_issue(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    first = _process(
        tmp_path,
        {
            "kind": "issue",
            "repo": REPO,
            "title": TITLE,
            "body": "Fingerprint: idle_with_open_work",
            "idempotency_key": "c1",
            "dedupe_key": "other-key-should-not-matter-for-class",
        },
        filer,
    )
    assert first.body.get("action") == "filed"
    second = _process(
        tmp_path,
        {
            "kind": "issue",
            "repo": REPO,
            "title": TITLE,
            "body": "later cycle evidence",
            "idempotency_key": "c2",
            "dedupe_key": "different-explicit",
        },
        filer,
    )
    assert second.body.get("action") == "skipped_open_monitor_receipt"
    assert second.body["number"] == first.body["number"]