"""FR #12499: flamingo-cloud2 exit_1 ear-cloud intake receipts are not shop FR work."""
from __future__ import annotations

from pathlib import Path

import gitclaim
import intake
import intake_receipt_roll

REPO = "SimonBarnett/bobiverse"
TITLE_12499 = "cloud seat flamingo-cloud2 exit_1"
BODY_12499 = (
    "what: cloud seat agent error\n"
    "where: flamingo-cloud2 job SimonBarnett/bobiverse#10567\n"
    "evidence: exit_1\n"
    "agent log: home/cloud-seats/flamingo-cloud2/agent.log\n"
    "fix: the ear raises exit_1 with POST /bob/v1/intake\n"
)


def test_fr12499_title_rolls_as_cloud_seat_exit_class():
    assert (
        intake_receipt_roll.receipt_class_for_title("cloud seat redqueen-cloud2 exit_1")
        == "cloud_seat_agent:redqueen:exit_1"
    )
    assert (
        intake_receipt_roll.receipt_class_for_title("cloud seat flamingo-cloud2 agent_exit")
        == "cloud_seat_agent:flamingo:agent_exit"
    )


def test_fr12499_connection_error_rolls_per_fingerprint():
    assert (
        intake_receipt_roll.receipt_class_for_title("cloud seat marchhare-cloud2 ConnectionError")
        == "cloud_seat_agent:marchhare:ConnectionError"
    )


def test_fr12499_issue_skip_fr_is_cloud_seat_agent_receipt():
    assert (
        gitclaim.issue_skip_fr_reason(
            title=TITLE_12499,
            labels=("via-intake",),
            body=BODY_12499,
        )
        == "cloud_seat_agent_receipt"
    )


def test_fr12499_real_fr_title_stays_offerable():
    assert (
        gitclaim.issue_skip_fr_reason(
            title="FR: stop offering cloud seat exit_1 intake receipts",
            body=BODY_12499,
            labels=("feature-request",),
        )
        is None
    )


def _process(home: Path, payload: dict, filer: intake.FakeGitHubFiler) -> intake.IntakeResult:
    return intake.process_intake(
        home,
        payload,
        filer=filer,
        rate=intake.RateLimiter(per_min=60),
        client_ip="127.0.0.1",
    )


def test_fr12499_intake_rolls_exit_1_to_keeper(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.issues.append(
        {
            "repo": REPO,
            "number": 12499,
            "title": TITLE_12499,
            "body": "keeper\n",
            "labels": ["via-intake"],
            "state": "open",
            "url": f"https://github.com/{REPO}/issues/12499",
        }
    )
    r = _process(
        tmp_path,
        {
            "kind": "issue",
            "repo": REPO,
            "title": "cloud seat flamingo-cloud2 exit_1",
            "body": BODY_12499.replace("#10567", "#10600"),
            "idempotency_key": "fr12499-roll",
        },
        filer,
    )
    assert r.body.get("action") == "duplicate_closed"
    assert r.body.get("keeper") == 12499