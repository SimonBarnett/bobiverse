"""FR #14932: closed keeper reopens when live starve probe active (no filed_after_heal twin)."""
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


def test_fr14932_dedupe_reopens_closed_keeper_when_live_starve_probe_true(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    first = intake.process_intake(
        tmp_path,
        {
            "kind": "fr",
            "repo": REPO,
            "title": TITLE,
            "body": _body("2026-12-30 00:03 Europe/London"),
            "dedupe_key": DKEY,
            "idempotency_key": "14932-a",
        },
        filer=filer,
        rate=intake.RateLimiter(per_min=60),
        client_ip="127.0.0.1",
    )
    keeper = int(first.body["number"])
    filer.close_issue(REPO, keeper, "healed")

    with patch.object(
        intake, "monitor_idle_open_work_starve_still_active_for_intake", return_value=True
    ):
        second = intake.process_intake(
            tmp_path,
            {
                "kind": "fr",
                "repo": REPO,
                "title": TITLE,
                "body": _body("2026-12-31 00:02 Europe/London"),
                "dedupe_key": DKEY,
                "idempotency_key": "14932-b",
            },
            filer=filer,
            rate=intake.RateLimiter(per_min=60),
            client_ip="127.0.0.1",
        )
    assert second.body.get("action") == "reopened_starve_still_active"
    assert int(second.body["number"]) == keeper
    assert filer.get_issue_state(REPO, keeper) == "open"
    assert len(filer.issues) == 1