"""FR #14731: relational context read for one installation URL."""
from __future__ import annotations

import json
import sqlite3

import airc_context
import bobcallback
from airc_store import open_airc_store


def _env(monkeypatch, db):
    monkeypatch.setenv("BOB_GITJOBS_SQLITE_PATH", str(db))
    monkeypatch.delenv("BOB_GITJOBS_SERVER", raising=False)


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


def test_read_context_returns_tree(tmp_path, monkeypatch):
    db = tmp_path / "git.sqlite"
    _env(monkeypatch, db)
    url = "https://acme.priority.example"
    meta = {"installation_url": url, "snapshot_at": "2026-12-14T12:00:00Z", "taken_by": "TABULA"}

    assert (
        _post(
            tmp_path,
            "procedure",
            {**meta, "exec": 1001, "ename": "ROOT", "type": "P", "title": "Root proc"},
        )[0]
        == 200
    )
    assert _post(tmp_path, "columns", {**meta, "exec": 1001, "column_id": 1, "name": "A"})[0] == 200
    assert _post(tmp_path, "columns", {**meta, "exec": 1001, "column_id": 2, "name": "B"})[0] == 200
    assert (
        _post(
            tmp_path,
            "triggers",
            {
                **meta,
                "form": 1001,
                "trig": 1,
                "textline": 1,
                "trigname": "T1",
                "trigger_code_id": "aa",
                "body": "x=1;",
            },
        )[0]
        == 200
    )
    assert (
        _post(
            tmp_path,
            "interface",
            {**meta, "exec": 3003, "ename": "IF1", "type": "I", "title": "Iface"},
        )[0]
        == 200
    )
    assert _post(tmp_path, "links", {**meta, "form": 1001, "linkno": 1, "exec_link": 3003})[0] == 200

    with open_airc_store() as store:
        assert store is not None
        doc = airc_context.read_context(store.raw, store.backend, url, 1001)

    assert doc["found"] is True
    assert doc["procedure"]["ename"] == "ROOT"
    assert [c["name"] for c in doc["columns"]] == ["A", "B"]
    assert doc["triggers"][0]["trigname"] == "T1"
    assert doc["interfaces"][0]["exec"] == 3003
    assert doc["interfaces"][0]["ename"] == "IF1"


def test_missing_exec_returns_not_found(tmp_path, monkeypatch):
    db = tmp_path / "git.sqlite"
    _env(monkeypatch, db)
    with open_airc_store() as store:
        assert store is not None
        doc = airc_context.read_context(
            store.raw, store.backend, "https://none.example", 99
        )
    assert doc["found"] is False