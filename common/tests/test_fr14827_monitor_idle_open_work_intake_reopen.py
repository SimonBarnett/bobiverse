"""FR #14827: reopen closed idle_with_open_work keeper while starve persists."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import intake

REPO = "SimonBarnett/bobiverse"
TITLE = intake.MONITOR_IDLE_OPEN_WORK_TITLE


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


def test_fr14827_reopen_closed_keeper_when_starve_still_active(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    first = _process(
        tmp_path,
        {
            "kind": "fr",
            "repo": REPO,
            "title": TITLE,
            "body": _body("2026-12-20 00:03 Europe/London"),
            "idempotency_key": "a",
        },
        filer,
    )
    assert first.body.get("action") == "filed"
    keeper = int(first.body["number"])
    filer.close_issue(REPO, keeper, "merged implement PR")

    with patch.object(
        intake, "monitor_idle_open_work_starve_still_active_for_intake", return_value=True
    ):
        second = _process(
            tmp_path,
            {
                "kind": "fr",
                "repo": REPO,
                "title": TITLE,
                "body": _body("2026-12-21 00:03 Europe/London"),
                "idempotency_key": "b",
            },
            filer,
        )
    assert second.body.get("action") == "reopened_starve_still_active"
    assert int(second.body["number"]) == keeper
    assert filer.get_issue_state(REPO, keeper) == "open"
    assert len(filer.issues) == 1


def test_fr14827_still_filed_after_heal_when_starve_gone(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    first = _process(
        tmp_path,
        {
            "kind": "fr",
            "repo": REPO,
            "title": TITLE,
            "body": _body("2026-12-20 00:03 Europe/London"),
            "idempotency_key": "heal-a",
        },
        filer,
    )
    keeper = int(first.body["number"])
    filer.close_issue(REPO, keeper, "healed")

    with patch.object(
        intake, "monitor_idle_open_work_starve_still_active_for_intake", return_value=False
    ):
        second = _process(
            tmp_path,
            {
                "kind": "fr",
                "repo": REPO,
                "title": TITLE,
                "body": _body("2026-12-21 00:02 Europe/London"),
                "idempotency_key": "heal-b",
            },
            filer,
        )
    assert second.body.get("action") == "filed_after_heal"
    assert int(second.body["number"]) != keeper
    assert len(filer.issues) == 2