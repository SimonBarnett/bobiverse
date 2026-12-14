"""MRB #14766 hostile: every airc kind route and error contract."""
from __future__ import annotations

import json

import bobairc

META = {
    "installation_url": "https://acme.priority.example",
    "send_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
    "snapshot_at": "2026-12-14T11:30:00Z",
    "taken_by": "TABULA",
}


def test_all_ten_kinds_accepted_by_router():
    assert len(bobairc.KINDS) == 10
    for kind in sorted(bobairc.KINDS):
        assert bobairc.is_airc_post_route(f"/bob/v1/airc/{kind}")
    assert not bobairc.is_airc_post_route("/bob/v1/airc/not-a-kind")


def test_kind_type_defaults_for_exec_kinds():
    store = bobairc.MemoryStore()
    for kind, want in [("procedure", "P"), ("form", "F"), ("interface", "I")]:
        code, raw = bobairc.handle_post(
            f"/bob/v1/airc/{kind}",
            json.dumps({**META, "exec": 100, "ename": kind.upper(), "title": "t"}).encode(),
            store,
        )
        assert code == 200 and json.loads(raw) == {"error": ""}
        assert store.rows["exec"][-1]["type"] == want


def test_report_action_include_write_exec_rows():
    store = bobairc.MemoryStore()
    payloads = [
        ("report", {"exec": 4004, "ename": "REP1", "type": "R", "title": "Rpt"}),
        ("action", {"exec": 5005, "ename": "ACT1", "type": "A", "title": "Act"}),
        ("include", {"exec": 6006, "ename": "INC1", "type": "N", "title": "Inc"}),
    ]
    for kind, extra in payloads:
        code, raw = bobairc.handle_post(
            f"/bob/v1/airc/{kind}",
            json.dumps({**META, **extra}).encode(),
            store,
        )
        assert code == 200 and json.loads(raw) == {"error": ""}
    types = {r["type"] for r in store.rows["exec"]}
    assert types == {"R", "A", "N"}


def test_steps_links_and_catalog_columns_paths():
    store = bobairc.MemoryStore()
    code, raw = bobairc.handle_post(
        "/bob/v1/airc/steps",
        json.dumps({**META, "prog": 7, "pos": 1, "name": "P1", "type": "CHAR"}).encode(),
        store,
    )
    assert json.loads(raw)["error"] == ""
    assert store.rows["progparam"][0]["prog"] == 7
    bobairc.handle_post(
        "/bob/v1/airc/links",
        json.dumps({**META, "fatform": 1, "sonform": 2, "pos": 0}).encode(),
        store,
    )
    assert store.rows["formlinks"][0]["sonform"] == 2
    bobairc.handle_post(
        "/bob/v1/airc/columns",
        json.dumps(
            {**META, "table": "PART", "cname": "PARTNAME", "title": "Name", "type": "CHAR", "width": 20}
        ).encode(),
        store,
    )
    assert store.rows["columns"][0]["cname"] == "PARTNAME"


def test_error_truncated_to_sixty_four_chars():
    code, raw = bobairc.handle_post(
        "/bob/v1/airc/procedure",
        b"not-json",
        bobairc.MemoryStore(),
    )
    err = json.loads(raw)["error"]
    assert code == 200 and err and len(err) <= 64