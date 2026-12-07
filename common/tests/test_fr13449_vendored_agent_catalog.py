"""FR #13449: catalog seed rows for vendored agent !build recipes (verified yml only)."""
from __future__ import annotations

import json
from pathlib import Path

import builds_catalog as bc
from repo_layout import ROOT

_SEED = ROOT / "common" / "defaults" / "builds-catalog.example.json"

_AGENT_ROWS = {
    "SimonBarnett/priority-mcp:.bobiverse/build.yml": "Priority Agent",
    "SimonBarnett/jeeves-mcp:.bobiverse/build.yml": "Jeeves Agent",
}


def _seed_entries() -> list[dict]:
    raw = json.loads(_SEED.read_text(encoding="utf-8"))
    assert isinstance(raw, list)
    return raw


def test_fr13449_seed_includes_verified_agent_recipes():
    by_yml = {row["yml"]: row for row in _seed_entries() if isinstance(row, dict) and row.get("yml")}
    assert set(_AGENT_ROWS).issubset(by_yml)
    for yml, name in _AGENT_ROWS.items():
        row = by_yml[yml]
        assert row["name"] == name
        assert row["ref"] == "main"
        assert row["install"] == "flamingo"
        assert row["version"] == ""
        entry, why = bc.validate_entry(row)
        assert why == "", row
        assert entry is not None
        assert entry.yml == yml


def test_fr13449_seed_excludes_skills_visionary_until_recipe_ships():
    ymls = {row.get("yml") for row in _seed_entries() if isinstance(row, dict)}
    assert "SimonBarnett/skills-visionary:.bobiverse/build.yml" not in ymls


def test_fr13449_agent_rows_unique_names_and_output_dirs():
    agents = [
        row
        for row in _seed_entries()
        if isinstance(row, dict) and row.get("yml") in _AGENT_ROWS
    ]
    names = [r["name"] for r in agents]
    outputs = [r["output"] for r in agents]
    assert len(names) == len(set(names))
    assert len(outputs) == len(set(outputs))