"""gitcust _save_sql must upsert — wipe-delete fails when Hours/Jira FK Customer."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "common" / "scripts"))


@pytest.fixture()
def sql_home(tmp_path, monkeypatch):
    db = tmp_path / "gitjobs.sqlite"
    monkeypatch.setenv("BOB_GITJOBS_SQLITE_PATH", str(db))
    monkeypatch.delenv("BOB_GITJOBS_CONNECTION_STRING", raising=False)
    monkeypatch.delenv("BOB_GITJOBS_SERVER", raising=False)
    # Force re-import path helpers that cache env
    for mod in ("gitjobs_conn", "gitjobs_store", "gitcust"):
        sys.modules.pop(mod, None)
    import gitcust
    import gitjobs_store

    with gitjobs_store.open_store() as gj:
        assert gj is not None
        conn = gj.raw
        conn.execute("PRAGMA foreign_keys=ON")
        # Seed one customer + a referencing row that blocks DELETE FROM Customer
        conn.execute(
            "INSERT INTO Customer (Name, Path) VALUES (?, ?)",
            ("seed", "seed"),
        )
        cid = int(
            conn.execute(
                "SELECT CustomerId FROM Customer WHERE Name=?", ("seed",)
            ).fetchone()[0]
        )
        conn.execute(
            "CREATE TABLE HoursHold ("
            "CustomerId INTEGER NOT NULL REFERENCES Customer(CustomerId))"
        )
        conn.execute("INSERT INTO HoursHold (CustomerId) VALUES (?)", (cid,))
    return gitcust, gitjobs_store, tmp_path


def test_save_sql_upsert_survives_fk_hold(sql_home):
    gitcust, gitjobs_store, _ = sql_home
    doc = {
        "customers": [
            {
                "name": "seed",
                "path": "seed",
                "tasks": [
                    {
                        "kind": "so",
                        "title": "Existing",
                        "path": "seed/SO1",
                    }
                ],
            },
            {
                "name": "medatech",
                "path": "medatech",
                "tasks": [
                    {
                        "kind": "so",
                        "title": "Staging - Report Procedure",
                        "path": "medatech/SO260386",
                    }
                ],
            },
        ]
    }
    assert gitcust._save_sql(doc) is True
    with gitjobs_store.open_store() as gj:
        names = sorted(
            r[0]
            for r in gj.raw.execute("SELECT Name FROM Customer").fetchall()
        )
        paths = sorted(
            r[0]
            for r in gj.raw.execute("SELECT Path FROM CustomerTask").fetchall()
        )
    assert "medatech" in names
    assert "seed" in names
    assert "medatech/SO260386" in paths


def test_old_wipe_would_fail_under_fk(sql_home):
    """Document the failure mode the upsert replaces."""
    _gitcust, gitjobs_store, _ = sql_home
    with gitjobs_store.open_store() as gj:
        conn = gj.raw
        conn.execute("PRAGMA foreign_keys=ON")
        with pytest.raises(Exception):
            conn.execute("DELETE FROM Customer")
            conn.commit()
