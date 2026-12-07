"""FR #12491: intake rolls reap: silent and seat/cloud GIVEUP receipts onto a keeper."""
from __future__ import annotations

from pathlib import Path

import intake
import intake_receipt_roll


REPO = "SimonBarnett/bobiverse"


def _process(home: Path, payload: dict, filer: intake.FakeGitHubFiler) -> intake.IntakeResult:
    return intake.process_intake(
        home,
        payload,
        filer=filer,
        rate=intake.RateLimiter(per_min=60),
        client_ip="127.0.0.1",
    )


def test_fr12491_receipt_class_helpers():
    assert intake_receipt_roll.receipt_class_for_title("reap: silent 1 (flamingo)") == "reap_silent"
    assert intake_receipt_roll.receipt_class_for_title("seat GIVEUP marchhare-1 FR x#1") == "seat_wire"
    assert intake_receipt_roll.receipt_class_for_title(
        "cloud seat redqueen-cloud2 giveup_no_reason"
    ) == "cloud_seat_agent:redqueen:giveup_no_reason"
    assert (
        intake_receipt_roll.receipt_class_for_title("cloud seat redqueen-cloud2 exit_1")
        == "cloud_seat_agent:redqueen:exit_1"
    )
    assert (
        intake_receipt_roll.receipt_class_for_title(
            "GIVEUP FR #12491 redqueen-cloud2 skill-dag-mcp-down"
        )
        == "cloud_seat_giveup"
    )
    assert intake_receipt_roll.receipt_class_for_title(
        "FIX: assign NACK GIVEUP and empty bored leave the seat in the tested state"
    ) is None
    assert (
        intake_receipt_roll.receipt_class_for_title(
            "FR #10119 GIVEUP: require_machine=ionos pin, worker on redqueen"
        )
        is None
    )


def test_fr12491_first_reap_silent_files_open(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    r = _process(
        tmp_path,
        {
            "kind": "issue",
            "repo": REPO,
            "title": "reap: silent 99 (flamingo)",
            "body": "what: pid wedged\n",
            "idempotency_key": "fr12491-a",
        },
        filer,
    )
    assert r.body.get("action") == "filed"
    assert len(filer.issues) == 1
    assert filer.issues[0]["state"] == "open"


def test_fr12491_reap_silent_rolls_to_oldest_keeper(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.issues.append(
        {
            "repo": REPO,
            "number": 11944,
            "title": "reap: silent 9324 (flamingo)",
            "body": "keeper\n",
            "labels": ["via-intake"],
            "state": "open",
            "url": f"https://github.com/{REPO}/issues/11944",
        }
    )
    filer.issues.append(
        {
            "repo": REPO,
            "number": 12000,
            "title": "reap: silent 888 (flamingo)",
            "body": "newer keeper sibling\n",
            "labels": ["via-intake"],
            "state": "open",
            "url": f"https://github.com/{REPO}/issues/12000",
        }
    )
    r = _process(
        tmp_path,
        {
            "kind": "issue",
            "repo": REPO,
            "title": "reap: silent 45264 (flamingo)",
            "body": "what: another pid\n",
            "idempotency_key": "fr12491-b",
        },
        filer,
    )
    assert r.body.get("action") == "duplicate_closed"
    assert r.body.get("keeper") == 11944
    assert len(filer.issues) == 3
    dup = [i for i in filer.issues if i["number"] == r.body["number"]][0]
    assert dup["state"] == "closed"
    keeper_comments = [c for c in filer.comments if c["number"] == 11944]
    assert len(keeper_comments) == 1
    assert "another pid" in keeper_comments[0]["body"]
    close_comments = [c for c in filer.comments if c["number"] == dup["number"]]
    assert close_comments
    assert "#11944" in close_comments[0]["body"]


def test_fr12491_cloud_seat_rolls_to_keeper(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.issues.append(
        {
            "repo": REPO,
            "number": 11968,
            "title": "cloud seat flamingo-cloud1 giveup_no_reason",
            "body": "keeper\n",
            "labels": ["via-intake"],
            "state": "open",
            "url": f"https://github.com/{REPO}/issues/11968",
        }
    )
    r = _process(
        tmp_path,
        {
            "kind": "issue",
            "repo": REPO,
            "title": "cloud seat flamingo-cloud1 giveup_no_reason",
            "body": "what: bare cloud GIVEUP\n",
            "idempotency_key": "fr12491-c",
        },
        filer,
    )
    assert r.body.get("action") == "duplicate_closed"
    assert r.body.get("keeper") == 11968
    assert any(c["number"] == 11968 for c in filer.comments)


def test_fr12491_cloud_connection_error_fingerprint_receipt_class():
    assert (
        intake_receipt_roll.receipt_class_for_title("cloud seat marchhare-cloud2 ConnectionError")
        == "cloud_seat_agent:marchhare:ConnectionError"
    )


def test_fr12491_find_oldest_open_keeper():
    issues = [
        {"repo": REPO, "number": 12000, "title": "reap: silent 2 (x)", "state": "open"},
        {"repo": REPO, "number": 11944, "title": "reap: silent 1 (x)", "state": "open"},
        {"repo": REPO, "number": 500, "title": "reap: silent 0 (x)", "state": "closed"},
    ]
    hit = intake_receipt_roll.find_oldest_open_keeper(issues, REPO, "reap_silent")
    assert hit is not None
    assert hit["number"] == 11944