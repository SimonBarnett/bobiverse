"""FR #14361: walrus ircJeeves deploy/restart FR #14359 must pin walrus; offer-gap stays unpinned."""
from __future__ import annotations

import sys

from repo_layout import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "common" / "scripts"))

import bobreport  # noqa: E402
import focus_ignore as fi  # noqa: E402
import gitclaim  # noqa: E402
import registered_machines  # noqa: E402

TITLE_14359 = (
    "regression: walrus .jeeves outbox.pos still 0 after ircJeeves restart (#14342 tip not live)"
)
BODY_14359 = (
    "walrus ircJeeves RUNNING after restart. "
    "Outbox path Administrator `.jeeves\\outbox.txt`. "
    "Install tip with #14344 outbox stall watch."
)


def test_fr14361_hard_pin_14359_walrus():
    assert (
        gitclaim.infer_require_machine(
            title=TITLE_14359,
            body=BODY_14359,
            labels=("feature-request", "via-intake"),
            repo="SimonBarnett/bobiverse",
            ident="#14359",
        )
        == "walrus"
    )


def test_fr14361_walrus_jeeves_restart_title_pins_without_label():
    assert (
        gitclaim.infer_require_machine(
            title=TITLE_14359,
            body="short body",
            labels=("feature-request",),
            repo="SimonBarnett/bobiverse",
            ident="#99999",
        )
        == "walrus"
    )


def test_fr14361_mrb_title_skips_walrus_deploy_title_cue():
    """FR #10200: MRB review rows must not title-pin walrus ircJeeves deploy cues."""
    assert (
        gitclaim.infer_require_machine(
            title=TITLE_14359,
            body="",
            labels=("feature-request",),
            repo="SimonBarnett/bobiverse",
            ident="#99999",
            task="MRB",
        )
        == ""
    )


def test_fr14361_offer_gap_receipt_stays_unpinned():
    assert (
        gitclaim.infer_require_machine(
            title="offer-gap: FR #14359 walrus deploy offered to flamingo-cursor2",
            body=(
                "what: FR #14359 is walrus ircJeeves install/restart/verify ops.\n"
                "fix: stamp needs-walrus on deploy-class FRs.\n"
            ),
            labels=("via-intake",),
            repo="SimonBarnett/bobiverse",
            ident="#14361",
        )
        == ""
    )
    assert ("simonbarnett/bobiverse", "#14361") in gitclaim._REQUIRE_MACHINE_ISSUE_UNPINS


def test_fr14361_offer_focus_skips_flamingo_for_14359_shape(tmp_path, monkeypatch):
    """FR #14383: pre-pin sticky offered_to must not block walrus after hard-pin lands."""
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    home = tmp_path
    registered_machines.save_registered(home, {"walrus", "flamingo"})
    doc = bobreport.empty_digest()
    for mid, pid in (("walrus", 1), ("flamingo", 7376)):
        doc["machines"][mid] = bobreport._empty_machine(mid)
        doc["machines"][mid]["worker_list"] = [
            {
                "nick": f"{mid}-{pid}",
                "state": "idle",
                "work": "",
                "updated": "2026-12-11T22:00:00Z",
            },
            {
                "nick": f"{mid}-cursor2",
                "state": "idle",
                "work": "",
                "updated": "2026-12-11T22:00:00Z",
            },
        ]
    bobreport.save_digest(home, doc)
    row = {
        "task": "FR",
        "repo": "SimonBarnett/bobiverse",
        "id": "#14359",
        "seq": 1,
        "ts": "t",
        "line": "FR SimonBarnett/bobiverse#14359",
        "title": TITLE_14359,
        "body": gitclaim._body_for_queue(BODY_14359),
        "labels": ["feature-request"],
        "state": "open",
        "offered_to": "flamingo-cursor2",
        "offered_ts": "2026-12-11T23:48:00+00:00",
        "offered_channel": "#flamingo",
    }
    gitclaim._stamp_require_machine(row)
    assert gitclaim.row_require_machine(row) == "walrus"
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [row], "accepted": [], "done": []},
    )
    fi.handle_focus_cmd(home, "hi bobiverse")

    _open = lambda *_a, **_k: True  # noqa: E731
    st_fl, job_fl = gitclaim.offer_focus_top(
        home, "flamingo-cursor2", "#flamingo", issue_open=_open
    )
    assert st_fl == "empty"
    assert job_fl is None

    st_w, job_w = gitclaim.offer_focus_top(home, "walrus-1", "#walrus", issue_open=_open)
    assert st_w == "ok"
    assert job_w is not None
    assert str(job_w.get("id") or "").lstrip("#") == "14359"