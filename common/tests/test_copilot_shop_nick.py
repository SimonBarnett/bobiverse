"""<machine>-copilotN is a shop seat. !bored must not be ignored."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import bobreport  # noqa: E402
import gitclaim  # noqa: E402
import gitjobs_http  # noqa: E402
import shop_listen  # noqa: E402


def test_copilot_nick_is_shop_seat():
    assert bobreport.parse_copilot_seat_nick("marchhare-copilot1") == (
        "marchhare",
        "copilot1",
    )
    assert bobreport.parse_copilot_seat_nick("marchhare-cloud1") is None
    assert gitclaim.canonical_worker_nick("marchhare-copilot1") == "marchhare-copilot1"
    assert gitclaim.worker_shop_channel("marchhare-copilot1") == "#marchhare"
    assert shop_listen.is_shop_worker_nick("marchhare-copilot1", "#marchhare")
    assert not shop_listen.is_shop_worker_nick("marchhare-copilot1", "#flamingo")


def test_copilot_giveup_is_not_bad_nick(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    import registered_machines

    registered_machines.save_registered(tmp_path, {"marchhare"})
    bobreport._SEAT_ROSTER_CACHE["key"] = None
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {"v": 1, "unaccepted": [], "accepted": [], "done": []},
    )
    out = shop_listen.handle_shop_worker_line(
        tmp_path,
        nick="marchhare-copilot1",
        channel="#marchhare",
        body="GIVEUP FR SimonBarnett/bobiverse#13045 reason=no-pull-url",
    )
    assert out["handled"] is True
    assert out["verb"] == "GIVEUP"
    assert out["status"] != "bad-nick"


def test_ready_job_drops_reap_and_seat_giveup_receipts():
    assert gitclaim._ready_job(
        {
            "repo": "SimonBarnett/bobiverse",
            "task": "FR",
            "issue_id": "13045",
            "title": "reap: silent 49336 (flamingo)",
        }
    ) is None
    assert gitclaim._ready_job(
        {
            "repo": "SimonBarnett/bobiverse",
            "task": "FR",
            "issue_id": "13060",
            "title": "seat GIVEUP marchhare-cloud2 FR SimonBarnett/bobiverse#13055",
        }
    ) is None
    assert gitclaim._ready_job(
        {
            "repo": "SimonBarnett/priority-mcp",
            "task": "FR",
            "issue_id": "862",
            "title": "Digest: ask D1 — Deterministic SC context builder",
        }
    ) is None
    job = gitclaim._ready_job(
        {
            "repo": "SimonBarnett/bobiverse",
            "task": "FR",
            "issue_id": "1",
            "title": "a real feature",
        }
    )
    assert job["id"] == "#1"


def test_work_list_skips_receipt_titles(monkeypatch):
    rows = [
        {
            "repo": "SimonBarnett/bobiverse",
            "task": "FR",
            "issue_id": "#13060",
            "title": "seat GIVEUP marchhare-cloud2 FR SimonBarnett/bobiverse#13055",
            "depends_on": [],
        },
        {
            "repo": "SimonBarnett/bobiverse",
            "task": "FR",
            "issue_id": "#13045",
            "title": "reap: silent 49336 (flamingo)",
            "depends_on": [],
        },
        {
            "repo": "SimonBarnett/bobiverse",
            "task": "FR",
            "issue_id": "#2",
            "title": "a real feature",
            "depends_on": [],
        },
        {
            "repo": "SimonBarnett/priority-mcp",
            "task": "FR",
            "issue_id": "#862",
            "title": "Digest: ask D1 — Deterministic SC context builder",
            "depends_on": [],
        },
    ]
    monkeypatch.setattr(gitjobs_http, "_list", lambda *a, **k: rows)
    monkeypatch.setattr(gitjobs_http, "_open_keys", lambda *a, **k: set())
    monkeypatch.setattr(gitjobs_http, "_focus_ranks", lambda *a, **k: {})
    out = gitjobs_http._work_list(None, "sqlite", {})
    assert [row["issue_id"] for row in out] == ["#2"]
