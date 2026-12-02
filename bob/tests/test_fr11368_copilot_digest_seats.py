"""FR #11368: fleet digest lists ear Copilot seats (nick, model, token_state, up)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import bobreport
import copilot_dispatch as cd
import ear_cloud_workers as ecw_cloud
import ear_copilot_workers as ecw
import intake
import registered_machines as rm

ALLOW = {"127.0.0.1"}


def bobcallback_handle(home: Path, obj: dict) -> tuple[int, object]:
    import bobcallback

    return bobcallback.handle_request(
        "POST",
        "/bob/v1/report",
        {"Content-Type": "application/json"},
        json.dumps(obj).encode(),
        "127.0.0.1",
        home,
        ALLOW,
        filer=intake.FakeGitHubFiler(),
    )


@pytest.fixture()
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    rm.sync_from_chanserv(tmp_path, ["#bobiverse", "#flamingo", "#marchhare"])
    bobreport._SEAT_ROSTER_CACHE["key"] = None
    return tmp_path


def _allowance_file(home: Path) -> None:
    (home / "copilot-allowance.json").write_text(
        json.dumps(
            {
                "remaining": 12,
                "state": "ok",
                "unlimited": False,
                "fetched_at": "2026-12-01T12:00:00Z",
            }
        )
        + "\n",
        encoding="utf-8",
    )


def test_copilot_on_one_seat_up_in_digest(home: Path, monkeypatch: pytest.MonkeyPatch):
    _allowance_file(home)
    assert cd.has_allowance(home)
    rows = [
        {
            "nick": "flamingo-copilot1",
            "model": "Copilot-MRB",
            "token_state": "available",
            "up": True,
        }
    ]
    assert bobcallback_handle(
        home,
        {"op": "merge", "machine": "flamingo", "copilot_seats": rows},
    )[0] == 204
    doc = bobreport.build_digest_object(home, "Jeeves")
    seats = doc.get("copilot", {}).get("seats") or []
    assert seats == rows
    ent = (doc.get("machines") or {}).get("flamingo") or {}
    assert ent.get("copilot_seats") == rows


def test_copilot_off_empty_seats_in_digest(home: Path):
    assert bobcallback_handle(
        home,
        {"op": "merge", "machine": "flamingo", "copilot_seats": []},
    )[0] == 204
    doc = bobreport.build_digest_object(home, "Jeeves")
    assert doc.get("copilot", {}).get("seats") == []


def test_copilot_seats_omit_when_publish_stale(home: Path):
    rows = [
        {
            "nick": "flamingo-copilot1",
            "model": "Copilot-MRB",
            "token_state": "available",
            "up": True,
        }
    ]
    assert bobcallback_handle(
        home,
        {
            "op": "merge",
            "machine": "flamingo",
            "copilot_seats": rows,
            "lastSeen": "2020-01-01T00:00:00Z",
        },
    )[0] == 204
    doc = bobreport.build_digest_object(home, "Jeeves")
    assert doc.get("copilot", {}).get("seats") == []


def test_copilot_seats_omit_when_machine_offline(home: Path):
    rows = [
        {
            "nick": "flamingo-copilot1",
            "model": "Copilot-MRB",
            "token_state": "available",
            "up": True,
        }
    ]
    assert bobcallback_handle(
        home,
        {"op": "merge", "machine": "flamingo", "copilot_seats": rows, "online": True},
    )[0] == 204
    bobreport.shop_down(home, "flamingo")
    doc = bobreport.build_digest_object(home, "Jeeves")
    assert doc.get("copilot", {}).get("seats") == []


def test_ear_supervisor_rows_when_on(home: Path, monkeypatch: pytest.MonkeyPatch):
    _allowance_file(home)
    monkeypatch.setattr(ecw, "connected_copilot_nicks", lambda _m: ["flamingo-copilot1"])
    ecw.note_copilot_model("flamingo-copilot1", "Copilot-MRB")
    rows = ecw.copilot_seat_rows_for_digest(
        machine="flamingo",
        home=home,
        digest_doc={"copilot": {"start_allowance": True}},
        target=1,
        live_nicks=["flamingo-copilot1"],
    )
    assert rows == [
        {
            "nick": "flamingo-copilot1",
            "model": "Copilot-MRB",
            "token_state": "available",
            "up": True,
        }
    ]


def test_ear_supervisor_rows_empty_when_target_zero(home: Path, monkeypatch: pytest.MonkeyPatch):
    _allowance_file(home)
    monkeypatch.setattr(ecw, "connected_copilot_nicks", lambda _m: ["flamingo-copilot1"])
    assert ecw.copilot_seat_rows_for_digest(
        machine="flamingo",
        home=home,
        digest_doc={"copilot": {"start_allowance": True}},
        target=0,
        live_nicks=["flamingo-copilot1"],
    ) == []


def test_publish_shop_seat_posts_cloud_and_copilot(monkeypatch: pytest.MonkeyPatch):
    posted: list[dict] = []

    def _post(payload, timeout=8):
        posted.append(payload)
        return 204

    monkeypatch.setattr(bobreport, "post_report_json", _post)
    monkeypatch.setattr(bobreport, "is_worker_nick", lambda _n: True)
    assert ecw_cloud.publish_shop_seat("marchhare-cloud1")["machine"] == "marchhare"
    assert "state" not in posted[0]
    assert ecw_cloud.publish_shop_seat("marchhare-copilot1")["op"] == "worker-upsert"
    assert [p["nick"] for p in posted] == ["marchhare-cloud1", "marchhare-copilot1"]


def test_normalize_rejects_non_ear_managed_nick():
    """FR #11368: only <machine>-copilot<N> rows export (not Jeeves pid workers)."""
    bad = {"nick": "w-fl-12345", "model": "Copilot-MRB", "token_state": "available", "up": True}
    assert bobreport.normalize_copilot_seat_row(bad) is None


def test_supervisor_tick_publishes_peer_copilot_seats(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    import bob_copilot as bc
    import bobstat

    install = tmp_path / "install"
    home = tmp_path / "home"
    install.mkdir()
    home.mkdir()
    _allowance_file(home)
    bc.store_copilot_count(install, 1, home=home)
    publish_calls: list[str] = []

    def _fake_publish(home_p, mid, force=False):
        publish_calls.append(mid)

    monkeypatch.setattr(bobreport, "publish_local_peer_fuel", _fake_publish)
    sup = ecw.CopilotSupervisor(
        machine="flamingo",
        install_root=install,
        home=home,
        digest_doc={"copilot": {"start_allowance": True}},
        sleep=lambda _s: None,
        models_fetcher=lambda: ("Copilot-MRB", ""),
    )
    sup.tick()
    sup.tick()
    peer = bobstat.read_peer(home, "flamingo") or {}
    rows = peer.get("copilot_seats") or []
    assert len(rows) == 1
    assert rows[0]["nick"] == "flamingo-copilot1"
    assert rows[0]["model"] == "Copilot-MRB"
    assert publish_calls == ["flamingo"]