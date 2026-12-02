"""FR #12390 (S2): offer webhook handlers return JSON and avoid the old planner."""
from __future__ import annotations

import json
from pathlib import Path

import bobcallback
import gitclaim
import offer_webhooks
import registered_machines as rm


def _post(home: Path, path: str, obj: dict) -> tuple[int, dict]:
    code, raw = bobcallback.handle_request(
        "POST",
        path,
        {"Content-Type": "application/json"},
        json.dumps(obj).encode("utf-8"),
        "127.0.0.1",
        home,
        {"127.0.0.1"},
    )
    assert raw, "handler must return a body"
    assert not raw.strip().startswith(b"already ") and b"\n" not in raw[:80]
    doc = json.loads(raw.decode("utf-8"))
    assert isinstance(doc, dict)
    return code, doc


def _queue(home: Path, row: dict) -> None:
    doc = {"v": 1, "unaccepted": [row], "accepted": [], "done": []}
    gitclaim._write_queue(gitclaim.queue_path(home), doc)


def test_mark_offered_returns_json_and_stamps_row(tmp_path: Path, monkeypatch):
    home = tmp_path
    monkeypatch.setenv("BOB_DIGEST_HOME", str(home))
    rm.sync_from_chanserv(home, ["#flamingo"])

    row = {
        "repo": "SimonBarnett/bobiverse",
        "task": "FR",
        "id": "#12390",
        "url": "https://github.com/SimonBarnett/bobiverse/issues/12390",
        "title": "Mark a job for a seat",
    }
    _queue(home, row)

    def _boom(*_a, **_k):
        raise AssertionError("old offer planner must not run for mark-offered")

    for name in (
        "offer_focus_top",
        "offer_top",
        "offer_after_done",
        "offer_to_idle_seats",
    ):
        monkeypatch.setattr(gitclaim, name, _boom)

    import offer_preplan

    monkeypatch.setattr(offer_preplan, "rebuild_offer_preplan", _boom)
    monkeypatch.setattr(offer_preplan, "offer_preplan_order", _boom)

    code, doc = _post(
        home,
        offer_webhooks.MARK_OFFERED_PATH,
        {
            "repo": "SimonBarnett/bobiverse",
            "task": "FR",
            "id": "12390",
            "seat": "flamingo-2",
            "channel": "#flamingo",
        },
    )
    assert code == 200
    assert doc.get("ok") is True
    job = doc.get("job") or {}
    assert job.get("offered_to") == "flamingo-2"
    assert job.get("offered_via") == "mark-offered"

    stored = gitclaim.load_queue(home)["unaccepted"][0]
    assert stored.get("offered_to") == "flamingo-2"
    assert stored.get("offered_channel") == "#flamingo"


def test_mark_offered_module_has_no_planner_calls():
    assert offer_webhooks.source_has_no_planner_calls()
    src = (Path(__file__).resolve().parents[2] / "common" / "scripts" / "offer_webhooks.py").read_text(
        encoding="utf-8"
    )
    for call in (
        "offer_focus_top(",
        "offer_top(",
        "offer_after_done(",
        "offer_to_idle_seats(",
        "rebuild_offer_preplan(",
        "offer_preplan_order(",
        "import offer_preplan",
    ):
        assert call not in src


def test_mark_offered_missing_fields_json(tmp_path: Path, monkeypatch):
    home = tmp_path
    monkeypatch.setenv("BOB_DIGEST_HOME", str(home))
    rm.sync_from_chanserv(home, ["#flamingo"])
    code, doc = _post(home, offer_webhooks.MARK_OFFERED_PATH, {"repo": "SimonBarnett/bobiverse"})
    assert code == 400
    assert doc.get("ok") is False


def test_mark_offered_row_not_found_json(tmp_path: Path, monkeypatch):
    home = tmp_path
    monkeypatch.setenv("BOB_DIGEST_HOME", str(home))
    rm.sync_from_chanserv(home, ["#flamingo"])
    _queue(
        home,
        {
            "repo": "SimonBarnett/bobiverse",
            "task": "FR",
            "id": "#1",
            "url": "https://github.com/SimonBarnett/bobiverse/issues/1",
        },
    )
    code, doc = _post(
        home,
        offer_webhooks.MARK_OFFERED_PATH,
        {
            "repo": "SimonBarnett/bobiverse",
            "task": "FR",
            "id": "#9999",
            "seat": "flamingo-2",
        },
    )
    assert code == 404
    assert doc.get("error") == "row_not_found"