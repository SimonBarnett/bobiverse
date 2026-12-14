"""FR #14731: POST /bob/v1/airc/<kind> accepts envelopes and persists rows."""
from __future__ import annotations

import json
import sqlite3

import airc_webhook
import bobcallback


def _env(monkeypatch, db):
    monkeypatch.setenv("BOB_GITJOBS_SQLITE_PATH", str(db))
    monkeypatch.delenv("BOB_GITJOBS_SERVER", raising=False)
    monkeypatch.delenv("BOB_GITJOBS_CONNECTION_STRING", raising=False)


def _post(home, kind, payload):
    return bobcallback.handle_request(
        "POST",
        f"/bob/v1/airc/{kind}",
        {"Content-Type": "application/json"},
        json.dumps(payload).encode("utf-8"),
        "127.0.0.1",
        home,
        {"127.0.0.1"},
    )


def _base(url="https://acme.priority.example"):
    return {
        "installation_url": url,
        "snapshot_at": "2026-12-14T11:30:00Z",
        "taken_by": "TABULA",
    }


def test_is_airc_post_route_rejects_unknown_and_nested_paths():
    """MRB #14741: only single-segment known kinds are airc snapshot routes."""
    assert airc_webhook.is_airc_post_route("/bob/v1/airc/procedure")
    assert not airc_webhook.is_airc_post_route("/bob/v1/airc/notakind")
    assert not airc_webhook.is_airc_post_route("/bob/v1/airc/procedure/extra")


def test_procedure_accepts_and_inserts_exec(tmp_path, monkeypatch):
    db = tmp_path / "git.sqlite"
    _env(monkeypatch, db)
    payload = {
        **_base(),
        "exec": 1001,
        "ename": "ZMER_WWWSHOWSERIAL",
        "type": "P",
        "title": "Show serial",
    }
    code, body = _post(tmp_path, "procedure", payload)
    assert code == 200, body
    assert json.loads(body.decode()) == {"error": ""}
    conn = sqlite3.connect(db)
    row = conn.execute(
        "SELECT exec, ename, type, title, snapshot_at, taken_by FROM airc_exec "
        "WHERE installation_url=?",
        ("https://acme.priority.example",),
    ).fetchone()
    assert row == (1001, "ZMER_WWWSHOWSERIAL", "P", "Show serial", "2026-12-14T11:30:00Z", "TABULA")


def test_rejects_stack_field(tmp_path, monkeypatch):
    db = tmp_path / "git.sqlite"
    _env(monkeypatch, db)
    payload = {**_base(), "exec": 1, "stack": [1, 2]}
    code, body = _post(tmp_path, "procedure", payload)
    assert code == 400
    err = json.loads(body.decode())["error"]
    assert err and len(err) <= 64


def test_same_form_name_two_installations(tmp_path, monkeypatch):
    db = tmp_path / "git.sqlite"
    _env(monkeypatch, db)
    for url, ex in (
        ("https://a.example", 2002),
        ("https://b.example", 2002),
    ):
        code, _ = _post(
            tmp_path,
            "form",
            {**_base(url), "exec": ex, "ename": "ORDERS", "type": "F", "title": "Orders"},
        )
        assert code == 200
    conn = sqlite3.connect(db)
    assert conn.execute("SELECT COUNT(*) FROM airc_exec").fetchone()[0] == 2


def test_triggers_stores_code_once_and_line(tmp_path, monkeypatch):
    db = tmp_path / "git.sqlite"
    _env(monkeypatch, db)
    trig_line = {
        **_base(),
        "form": 2002,
        "trig": 17,
        "trigname": "CHECKSERIAL",
        "textline": 1,
        "incform": 0,
        "trigger_code_id": "9f3a",
        "body": ":OK = 1;",
    }
    code, body = _post(tmp_path, "triggers", trig_line)
    assert code == 200, body
    assert json.loads(body.decode())["error"] == ""
    conn = sqlite3.connect(db)
    assert conn.execute("SELECT body FROM airc_trigger_code WHERE trigger_code_id='9f3a'").fetchone()[
        0
    ] == ":OK = 1;"
    line = conn.execute(
        "SELECT trigger_code_id, trigname FROM airc_triggers WHERE form=2002 AND trig=17"
    ).fetchone()
    assert line == ("9f3a", "CHECKSERIAL")
    assert "text" not in {c[1].lower() for c in conn.execute("PRAGMA table_info(airc_triggers)")}


def test_all_kind_routes_return_bounded_errors(tmp_path, monkeypatch):
    db = tmp_path / "git.sqlite"
    _env(monkeypatch, db)
    kinds = (
        "procedure",
        "form",
        "interface",
        "report",
        "action",
        "include",
        "triggers",
        "columns",
        "steps",
        "links",
    )
    for kind in kinds:
        code, body = _post(tmp_path, kind, {"snapshot_at": "x"})
        assert code == 400
        err = json.loads(body.decode())["error"]
        assert err and len(err) <= 64


def test_columns_steps_links_round_trip(tmp_path, monkeypatch):
    db = tmp_path / "git.sqlite"
    _env(monkeypatch, db)
    base = _base()
    assert _post(tmp_path, "procedure", {**base, "exec": 9, "ename": "P", "type": "P"})[0] == 200
    assert (
        _post(
            tmp_path,
            "columns",
            {**base, "exec": 9, "column_id": 3, "name": "SERIAL"},
        )[0]
        == 200
    )
    assert _post(tmp_path, "steps", {**base, "exec": 9, "step": 1, "title": "open"})[0] == 200
    assert (
        _post(
            tmp_path,
            "links",
            {**base, "form": 9, "linkno": 1, "exec_link": 55},
        )[0]
        == 200
    )
    assert (
        _post(
            tmp_path,
            "interface",
            {**base, "exec": 55, "ename": "IFACE", "type": "I", "title": "Face"},
        )[0]
        == 200
    )