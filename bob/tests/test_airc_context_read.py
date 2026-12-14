"""FR #14731: an agent can read one installation's posted tree."""
from __future__ import annotations

import json

import bobairc

META = {
    "installation_url": "https://acme.priority.example",
    "send_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
    "snapshot_at": "2026-12-14T11:30:00Z",
    "taken_by": "TABULA",
}


def test_read_returns_procedure_columns_triggers_and_interface():
    store = bobairc.MemoryStore()

    def post(kind, extra):
        bobairc.handle_post("/bob/v1/airc/" + kind, json.dumps({**META, **extra}).encode(), store)

    post("procedure", {"exec": 1001, "ename": "ZMER_WWWSHOWSERIAL", "type": "P", "title": "Show serial"})
    post("interface", {"exec": 3003, "ename": "LOAD", "type": "I", "title": "Load"})
    post("columns", {"form": 1001, "name": "SERIAL", "title": "Serial", "type": "CHAR", "width": 16})
    bobairc.handle_post("/bob/v1/airc/triggers", json.dumps({"trigger_code_id": "9f3a", "body": ":OK = 1;"}).encode(), store)
    post("triggers", {"form": 1001, "trig": 17, "trigname": "CHECKSERIAL", "textline": 1, "trigger_code_id": "9f3a"})
    tree = bobairc.read_context(store, installation_url=META["installation_url"])
    names = {row["ename"] for row in tree["exec"]}
    assert names == {"ZMER_WWWSHOWSERIAL", "LOAD"}
    assert tree["formclmns"][0]["name"] == "SERIAL"
    assert tree["triggers"][0]["trigname"] == "CHECKSERIAL"
    assert tree["trigger_code"][0]["body"] == ":OK = 1;"
