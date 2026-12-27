"""FR #14836: open idle_with_open_work monitor keeper skips repeat intake."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import intake

REPO = "SimonBarnett/bobiverse"
TITLE = intake.MONITOR_IDLE_OPEN_WORK_TITLE
DKEY = intake.derive_monitor_idle_open_work_dedupe_key(TITLE, "Fingerprint: idle_with_open_work")


def _body(ts: str) -> str:
    return (
        "1. What — monitor check idle_seats returned not ok. "
        "Fingerprint: idle_with_open_work\r\n"
        f"3. Evidence — {ts}. Check idle_seats.\r\n"
    )


def test_fr14836_open_keeper_skips_repeat_intake_without_comment(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    first = intake.process_intake(
        tmp_path,
        {
            "kind": "fr",
            "repo": REPO,
            "title": TITLE,
            "body": _body("2026-12-24 00:03 Europe/London"),
            "dedupe_key": DKEY,
            "idempotency_key": "14836-a",
        },
        filer=filer,
        rate=intake.RateLimiter(per_min=60),
        client_ip="127.0.0.1",
    )
    keeper = int(first.body["number"])
    assert filer.get_issue_state(REPO, keeper) == "open"
    comment_count = len(
        [c for c in filer.comments if int(c.get("number") or 0) == keeper]
    )

    with patch.object(
        intake, "monitor_idle_open_work_starve_still_active_for_intake", return_value=True
    ):
        second = intake.process_intake(
            tmp_path,
            {
                "kind": "fr",
                "repo": REPO,
                "title": TITLE,
                "body": _body("2026-12-25 00:03 Europe/London"),
                "dedupe_key": DKEY,
                "idempotency_key": "14836-b",
            },
            filer=filer,
            rate=intake.RateLimiter(per_min=60),
            client_ip="127.0.0.1",
        )

    assert second.body.get("action") == "skipped_open_monitor_receipt"
    assert int(second.body["number"]) == keeper
    assert len(filer.issues) == 1
    assert (
        len([c for c in filer.comments if int(c.get("number") or 0) == keeper])
        == comment_count
    )


def test_fr14836_still_comments_when_starve_probe_healed(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    first = intake.process_intake(
        tmp_path,
        {
            "kind": "fr",
            "repo": REPO,
            "title": TITLE,
            "body": _body("2026-12-24 00:03 Europe/London"),
            "dedupe_key": DKEY,
            "idempotency_key": "14836-c",
        },
        filer=filer,
        rate=intake.RateLimiter(per_min=60),
        client_ip="127.0.0.1",
    )
    keeper = int(first.body["number"])

    with patch.object(
        intake, "monitor_idle_open_work_starve_still_active_for_intake", return_value=False
    ):
        second = intake.process_intake(
            tmp_path,
            {
                "kind": "fr",
                "repo": REPO,
                "title": TITLE,
                "body": _body("2026-12-26 00:03 Europe/London"),
                "dedupe_key": DKEY,
                "idempotency_key": "14836-d",
            },
            filer=filer,
            rate=intake.RateLimiter(per_min=60),
            client_ip="127.0.0.1",
        )

    assert second.body.get("action") == "commented"
    assert int(second.body["number"]) == keeper
    assert any(int(c.get("number") or 0) == keeper for c in filer.comments)