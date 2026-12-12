"""FR #14455: twin dedupe on closed seat-wire receipts comments only; never reopen."""
from __future__ import annotations

from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"


def _process(home: Path, payload: dict, filer: intake.FakeGitHubFiler) -> intake.IntakeResult:
    return intake.process_intake(
        home,
        payload,
        filer=filer,
        rate=intake.RateLimiter(per_min=60),
        client_ip="127.0.0.1",
    )


def _seat_giveup_payload(*, idem: str, job: str, reason: str, seat: str) -> dict:
    title = f"seat GIVEUP {seat} {job}"
    body = (
        f"what: seat GIVEUP\nwhere: nick {seat}\n"
        f"evidence: GIVEUP {job} reason={reason}\n"
    )
    return {
        "kind": "issue",
        "repo": REPO,
        "title": title,
        "body": body,
        "idempotency_key": idem,
    }


def test_fr14455_closed_seat_wire_msgfp_comments_without_reopen(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    p1 = _seat_giveup_payload(
        idem="14455-a",
        seat="redqueen-cloud1",
        job="FR SimonBarnett/hours-mcp#49",
        reason="no local git checkout for the repo",
    )
    r1 = _process(tmp_path, p1, filer)
    assert r1.body.get("action") == "filed"
    n = r1.body["number"]
    filer.issues[0]["state"] = "closed"

    p2 = _seat_giveup_payload(
        idem="14455-b",
        seat="redqueen-cloud2",
        job="FR SimonBarnett/hours-mcp#49",
        reason="no local git checkout for the repo",
    )
    r2 = _process(tmp_path, p2, filer)
    assert r2.body.get("action") == "commented"
    assert r2.body.get("number") == n
    assert filer.issues[0]["state"] == "closed"
    assert len(filer.comments) == 1


def test_fr14455_locked_closed_never_reopens(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    p1 = _seat_giveup_payload(
        idem="14455-lock-a",
        seat="marchhare-cloud1",
        job="MRB SimonBarnett/bobiverse#1",
        reason="exit_1",
    )
    r1 = _process(tmp_path, p1, filer)
    n = r1.body["number"]
    filer.issues[0]["state"] = "closed"
    filer.issues[0]["locked"] = True

    p2 = _seat_giveup_payload(
        idem="14455-lock-b",
        seat="marchhare-cloud2",
        job="MRB SimonBarnett/bobiverse#2",
        reason="exit_1",
    )
    r2 = _process(tmp_path, p2, filer)
    assert r2.body.get("action") == "commented"
    assert filer.issues[0]["state"] == "closed"


def test_fr14455_helper_detects_receipt_classes():
    assert intake.dedupe_closed_receipt_keep_closed(
        "seat GIVEUP foo FR SimonBarnett/bobiverse#1",
        "reason=x",
    )
    assert intake.dedupe_closed_receipt_keep_closed(
        "import failure",
        "no local git checkout for SimonBarnett/hours-mcp",
    )
    assert not intake.dedupe_closed_receipt_keep_closed(
        "import failure: awin merge",
        "merge threw E_MERGE",
    )