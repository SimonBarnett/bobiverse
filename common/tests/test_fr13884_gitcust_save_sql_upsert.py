"""FR #13884: gitcust _save_sql upserts when Hours/JiraTicket FKs block wipe-delete."""
from __future__ import annotations

import re
import sqlite3
import sys
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "common" / "scripts"))

import gitcust  # noqa: E402
import gitjobs_store  # noqa: E402

_WIPE = re.compile(
    r"^\s*DELETE\s+FROM\s+(Customer|CustomerTask|CustomerRepo|gitjobs\.Customer"
    r"|gitjobs\.CustomerTask|gitjobs\.CustomerRepo)\s*;?\s*$",
    re.I,
)


class _GuardConn:
    """Reject catalog wipe-delete like MSSQL FK_gitjobs_Hours_Customer would."""

    def __init__(self, raw):
        self._raw = raw

    def execute(self, sql, params=()):
        if _WIPE.match(str(sql or "")):
            raise sqlite3.IntegrityError("FK would block wipe-delete")
        return self._raw.execute(sql, params)

    def __getattr__(self, name):
        return getattr(self._raw, name)


def test_fr13884_save_sql_upsert_with_hours_fk(tmp_path, monkeypatch):
    db = tmp_path / "gitjobs.db"
    monkeypatch.setenv("BOB_GITJOBS_SQLITE_PATH", str(db))
    home = tmp_path / "home"
    home.mkdir()

    with gitjobs_store.open_store() as gj:
        assert gj is not None
        conn = gj.raw
        conn.execute(
            "INSERT INTO Customer (Name, Path) VALUES (?, ?)",
            ("legacy", "legacy"),
        )
        cid = int(conn.execute("SELECT CustomerId FROM Customer WHERE Name=?", ("legacy",)).fetchone()[0])
        conn.execute(
            "INSERT INTO CustomerTask (CustomerId, Kind, Title, Path) VALUES (?, ?, ?, ?)",
            (cid, "sc", "Legacy task", "legacy/SC1"),
        )
        conn.execute(
            "INSERT INTO Hours (HoursId, IdempotencyKey, CustomerId, TaskCustomerId, "
            "TaskKind, TaskPath, Agent, Status, StartUtc, PayloadJson, UpdatedAtUtc) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "h1",
                "idem1",
                cid,
                cid,
                "sc",
                "legacy/SC1",
                "agent",
                "closed",
                "2026-01-01T00:00:00Z",
                "{}",
                "2026-01-01T00:00:00Z",
            ),
        )

    _real_open = gitjobs_store.open_store

    @contextmanager
    def open_store_guarded():
        with _real_open() as gj:
            if gj is not None:
                gj = gitjobs_store.GitjobsConn(_GuardConn(gj.raw), gj.backend)
            yield gj

    monkeypatch.setattr(gitjobs_store, "open_store", open_store_guarded)

    doc = {
        "customers": [
            {
                "name": "legacy",
                "path": "legacy",
                "tasks": [{"kind": "sc", "title": "Legacy task", "path": "legacy/SC1"}],
            },
            {
                "name": "medatech",
                "path": "medatech",
                "tasks": [
                    {
                        "kind": "so",
                        "title": "SO260386",
                        "path": "medatech/SO260386",
                    }
                ],
            },
        ]
    }
    gitcust.save_store(home, doc)
    loaded = gitcust.load_store(home)
    names = {c["name"] for c in loaded["customers"]}
    assert names == {"legacy", "medatech"}
    medatech = next(c for c in loaded["customers"] if c["name"] == "medatech")
    assert medatech["tasks"][0]["path"] == "medatech/SO260386"