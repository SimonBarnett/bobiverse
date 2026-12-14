"""FR #14731: one POST per airc kind writes rows and returns JSON error."""
from __future__ import annotations

import json

import bobairc
import bobcallback

META = {
    "installation_url": "https://acme.priority.example",
    "send_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
    "snapshot_at": "2026-12-14T11:30:00Z",
    "taken_by": "TABULA",
}


def test_is_airc_post_route_rejects_unknown_and_nested_paths():
    """MRB #14741: only single-segment known kinds are airc snapshot routes."""
    assert bobairc.is_airc_post_route("/bob/v1/airc/procedure")
    assert not bobairc.is_airc_post_route("/bob/v1/airc/notakind")
    assert not bobairc.is_airc_post_route("/bob/v1/airc/procedure/extra")


def _post(store, kind, extra):
    body = json.dumps({**META, **extra}).encode()
    code, payload = bobairc.handle_post(f"/bob/v1/airc/{kind}", body, store)
    assert code == 200
    return json.loads(payload)


def test_procedure_inserts_exec_and_empty_error():
    store = bobairc.MemoryStore()
    out = _post(store, "procedure", {"exec": 1001, "ename": "ZMER_WWWSHOWSERIAL", "type": "P", "title": "Show serial"})
    assert out == {"error": ""}
    row = store.rows["exec"][0]
    assert row["exec"] == 1001
    assert row["ename"] == "ZMER_WWWSHOWSERIAL"
    assert "stack" not in row


def test_two_urls_are_two_form_rows():
    store = bobairc.MemoryStore()
    _post(store, "form", {"exec": 2002, "ename": "ORDERS", "type": "F", "title": "Orders"})
    other = dict(META)
    other["installation_url"] = "https://other.priority.example"
    body = json.dumps({**other, "exec": 2002, "ename": "ORDERS", "type": "F", "title": "Orders"}).encode()
    bobairc.handle_post("/bob/v1/airc/form", body, store)
    urls = {row["installation_url"] for row in store.rows["exec"]}
    assert urls == {"https://acme.priority.example", "https://other.priority.example"}


def test_trigger_body_is_one_row_and_line_stores_id():
    store = bobairc.MemoryStore()
    code, payload = bobairc.handle_post(
        "/bob/v1/airc/triggers",
        json.dumps({"trigger_code_id": "9f3a", "body": ":OK = 1;"}).encode(),
        store,
    )
    assert json.loads(payload)["error"] == ""
    _post(store, "triggers", {"form": 2002, "trig": 17, "trigname": "CHECKSERIAL", "textline": 1, "incform": 0, "trigger_code_id": "9f3a"})
    assert store.rows["trigger_code"][0]["body"] == ":OK = 1;"
    assert store.rows["formtrigtext"][0]["trigger_code_id"] == "9f3a"
    assert "text" not in store.rows["formtrigtext"][0]


def test_stack_is_rejected():
    store = bobairc.MemoryStore()
    code, payload = bobairc.handle_post(
        "/bob/v1/airc/procedure",
        json.dumps({**META, "exec": 1, "ename": "X", "stack": []}).encode(),
        store,
    )
    err = json.loads(payload)["error"]
    assert code == 200 and err and len(err) <= 64
    assert "exec" not in store.rows


def test_callback_route_is_allowed(monkeypatch):
    mem = bobairc.MemoryStore()

    class _Store:
        def add(self, table, row):
            mem.add(table, row)

    monkeypatch.setattr(bobairc, "SqlStore", _Store)
    code, payload = bobcallback.handle_request(
        "POST",
        "/bob/v1/airc/interface",
        {},
        json.dumps({**META, "exec": 9, "ename": "WWW", "type": "I", "title": "Web"}).encode(),
        "127.0.0.1",
        __import__("pathlib").Path("."),
        allow_ips={"127.0.0.1"},
    )
    assert code == 200
    assert json.loads(payload)["error"] == ""
    assert mem.rows["exec"][0]["type"] == "I"
