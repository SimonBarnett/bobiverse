"""FR #13485: GET /bob/v1/builds reflects on-disk builds-catalog.json when SQL is stale."""
from __future__ import annotations

import json
from pathlib import Path

import builds_catalog as bc


def _entry(name: str = "from-file") -> dict:
    return {
        "name": name,
        "yml": "SimonBarnett/bobiverse:.bobiverse/build.yml",
        "output": r"D:\Temp\out",
        "install": "fleet",
        "dep": [],
        "version": "1.0.0",
        "ref": "main",
    }


def _sql_row(name: str = "from-sql") -> bc.BuildCatalogEntry:
    return bc.BuildCatalogEntry(
        name=name,
        yml="SimonBarnett/bobiverse:.bobiverse/build.yml",
        output=r"D:\Temp\sql",
        install="flamingo",
        dep=[],
        version="0.9.0",
        ref="main",
    )


def test_load_catalog_file_prefers_disk_over_sql(tmp_path: Path, monkeypatch):
    path = tmp_path / bc.BUILDS_CATALOG_NAME
    path.write_text(json.dumps([_entry("disk-five")]), encoding="utf-8")

    monkeypatch.setattr(bc, "_builds_sql", lambda: True)
    monkeypatch.setattr(bc, "_load_builds_sql", lambda: [_sql_row("stale-sql")])

    rows = bc.load_catalog_file(tmp_path)
    assert len(rows) == 1
    assert rows[0].name == "disk-five"


def test_handle_builds_get_rereads_file_each_call(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(bc, "_builds_sql", lambda: True)
    monkeypatch.setattr(bc, "_load_builds_sql", lambda: [_sql_row()])

    path = tmp_path / bc.BUILDS_CATALOG_NAME
    path.write_text(json.dumps([_entry("first")]), encoding="utf-8")
    _code1, body1 = bc.handle_builds_get(tmp_path)
    assert json.loads(body1.decode("utf-8"))[0]["name"] == "first"

    path.write_text(
        json.dumps([_entry("first"), _entry("second")]),
        encoding="utf-8",
    )
    _code2, body2 = bc.handle_builds_get(tmp_path)
    names = [r["name"] for r in json.loads(body2.decode("utf-8"))]
    assert names == ["first", "second"]


def test_load_catalog_file_falls_back_to_sql_when_file_missing(
    tmp_path: Path, monkeypatch
):
    monkeypatch.setattr(bc, "_builds_sql", lambda: True)
    monkeypatch.setattr(bc, "_load_builds_sql", lambda: [_sql_row("sql-only")])

    rows = bc.load_catalog_file(tmp_path)
    assert len(rows) == 1
    assert rows[0].name == "sql-only"