"""FR #14414: models catalog agent list includes Hours beside Plan, Priority, and Jeeves."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "common" / "scripts"))

import models_catalog as mc  # noqa: E402

_PEER_AGENTS = ("Plan", "Priority", "Jeeves")


def test_hours_agent_row_when_plan_priority_jeeves_present():
    names = [row["agent"] for row in mc.default_agent_rows()]
    for peer in _PEER_AGENTS:
        assert peer in names
    assert "Hours" in names
    hours = next(row for row in mc.default_agent_rows() if row["agent"] == "Hours")
    assert hours["cli"] == "Grok Build"


def test_project_agent_rows_synthesizes_hours_when_store_omits_it():
    """Stored catalogs without Hours still get a blank Hours row on PUT projection."""
    rows = mc.project_agent_rows(
        [{"agent": "Plan", "cli": "Grok Build", "model": "m", "context": "256", "effort": "low"}]
    )
    names = [r["agent"] for r in rows]
    assert "Hours" in names
    hours = next(r for r in rows if r["agent"] == "Hours")
    assert hours["cli"] == "Grok Build"