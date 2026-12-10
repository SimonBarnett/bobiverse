"""FR #14306: chair offer-gap intakes for CLOSED FR re-offers are not shop FR work."""
from __future__ import annotations

import bobreport
import gitclaim
import intake_receipt_roll
import registered_machines

REPO = "SimonBarnett/bobiverse"
_TITLE_14306 = "chair re-offered closed FR #13323 seat_wire intake"
_BODY_14306 = (
    "what: Jeeves offered FR SimonBarnett/bobiverse#13323 to redqueen-cursor1 "
    "after issue closed duplicate 2026-12-05\n"
    "fix: resync should skip closed seat-wire cloud seat via-intake receipts\n"
)
_OFFER_GAP = "offer gap: FR 13343 re-offered after CLOSED not_planned"


def test_fr14306_intake_title_skips_as_seat_wire_receipt():
    assert (
        gitclaim.issue_skip_fr_reason(
            title=_TITLE_14306,
            body=_BODY_14306,
            labels=("via-intake",),
            state="open",
        )
        == "seat_wire_intake_receipt"
    )


def test_fr14306_offer_gap_closed_title_skips_with_via_intake():
    assert (
        gitclaim.issue_skip_fr_reason(
            title=_OFFER_GAP,
            body="what: chair offered closed FR\n",
            labels=("via-intake",),
            state="open",
        )
        == "seat_wire_intake_receipt"
    )


def test_fr14306_chair_reoffered_giveup_stays_offerable():
    """Distinct from closed-FR offer-gap receipts (FR #1363)."""
    assert (
        gitclaim.issue_skip_fr_reason(
            title="chair re-offered FR after GIVEUP",
            labels=("via-intake", "feature-request"),
            state="open",
        )
        is None
    )


def test_fr14306_receipt_roll_classifies_closed_fr_offer_gap():
    assert (
        intake_receipt_roll.receipt_class_for_title(_TITLE_14306) == "seat_wire"
    )
    assert intake_receipt_roll.receipt_class_for_title(_OFFER_GAP) == "seat_wire"


def test_fr14306_ready_job_skips_closed_fr_offer_gap_intake():
    row = {
        "repo": REPO,
        "task": "FR",
        "issue_id": "14306",
        "title": _TITLE_14306,
        "payload": {"body": _BODY_14306, "labels": [{"name": "via-intake"}]},
    }
    assert gitclaim._ready_job(row) is None


def _home(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    registered_machines.save_registered(tmp_path, {"flamingo"})
    bobreport._SEAT_ROSTER_CACHE["key"] = None
    digest = bobreport.empty_digest()
    digest["machines"]["flamingo"] = bobreport._empty_machine("flamingo")
    digest["machines"]["flamingo"]["worker_list"] = [
        {
            "nick": "flamingo-cursor1",
            "state": "idle",
            "kind": "cursor",
            "start_model": "composer",
            "updated": "2026-12-10T20:00:00Z",
        }
    ]
    bobreport.save_digest(tmp_path, digest)
    return tmp_path


def test_fr14306_resync_does_not_enqueue_offer_gap_intake(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [], "accepted": [], "done": [], "workers": {}},
    )

    def fetch(url: str, force_refresh: bool = False):
        del force_refresh
        if "/issues?" in url:
            return [
                {
                    "number": 14306,
                    "title": _TITLE_14306,
                    "body": _BODY_14306,
                    "state": "open",
                    "labels": [{"name": "via-intake"}],
                }
            ]
        if "/pulls?" in url:
            return []
        return []

    out = gitclaim.resync_from_github(home, [REPO], fetch_json=fetch)
    assert out.get("added", 0) == 0
    doc = gitclaim._load_queue_unlocked(home)
    assert doc.get("unaccepted") == []


def test_fr14306_offer_focus_top_purges_queued_offer_gap_row(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    row = {
        "repo": REPO,
        "task": "FR",
        "id": "#14306",
        "seq": 1,
        "title": _TITLE_14306,
        "body": _BODY_14306,
        "labels": ["via-intake"],
        "state": "open",
        "url": f"https://github.com/{REPO}/issues/14306",
        "line": _TITLE_14306,
        "ts": "t",
    }
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [row], "accepted": [], "done": []},
    )
    st, job = gitclaim.offer_focus_top(
        home,
        "flamingo-cursor1",
        "#flamingo",
        issue_open=lambda *_a, **_k: True,
        is_pull=lambda *_a, **_k: False,
        pr_exists=lambda *_a, **_k: False,
    )
    assert st == "empty"
    assert job is None
    doc = gitclaim._load_queue_unlocked(home)
    assert doc.get("unaccepted") == []