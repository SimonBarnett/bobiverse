"""FR #14147: Grok Build agent rows keep effort/context when model is set."""

from __future__ import annotations

import json
from pathlib import Path

import models_catalog as mc


def _agents(**overrides: dict) -> list[dict[str, str]]:
    rows = mc.default_agent_rows()
    by_name = {r["agent"]: dict(r) for r in rows}
    for agent, patch in overrides.items():
        by_name[agent].update(patch)
    return [by_name[r["agent"]] for r in mc.default_agent_rows()]


def test_fr14147_put_fills_effort_from_catalog_defaults(tmp_path: Path):
    catalog = {
        "version": 1,
        "clis": {
            "grok-build": {
                "models": [
                    {
                        "model": "grok-4.7",
                        "contexts": ["256", "500"],
                        "efforts": ["high", "medium", "low"],
                    }
                ],
                "refreshed_at": "2026-12-09T00:00:00Z",
            }
        },
    }
    (tmp_path / mc.MODELS_CATALOG_NAME).write_text(
        json.dumps(catalog, separators=(",", ":")), encoding="utf-8"
    )
    body = json.dumps(
        {
            "agents": _agents(
                Jeeves={"model": "grok-4.7", "context": "", "effort": ""},
                Plan={"model": "grok-4.7", "context": "500", "effort": ""},
            )
        }
    ).encode("utf-8")
    code, _raw = mc.handle_models_put(body, tmp_path)
    assert code == 204
    saved = mc.load_catalog_file(tmp_path)
    jeeves = next(r for r in saved if r["agent"] == "Jeeves")
    plan = next(r for r in saved if r["agent"] == "Plan")
    assert jeeves["effort"] == "low"
    assert jeeves["context"] == "256"
    assert plan["effort"] == "low"
    assert plan["context"] == "500"


def test_fr14147_get_backfills_legacy_empty_effort(tmp_path: Path):
    path = tmp_path / mc.MODELS_CATALOG_NAME
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "agents": _agents(
                    Plan={"model": "grok-4.7", "context": "", "effort": ""},
                    Bob={"model": "grok-4.7", "context": "", "effort": ""},
                ),
                "clis": {
                    "grok-build": {
                        "models": [
                            {
                                "model": "grok-4.7",
                                "contexts": ["256"],
                                "efforts": ["medium", "low"],
                            }
                        ]
                    }
                },
            },
            separators=(",", ":"),
        ),
        encoding="utf-8",
    )
    rows = mc.load_catalog_file(tmp_path)
    plan = next(r for r in rows if r["agent"] == "Plan")
    bob = next(r for r in rows if r["agent"] == "Bob")
    assert plan["effort"] == "low"
    assert plan["context"] == "256"
    assert bob["effort"] == "low"
    copilot = next(r for r in rows if r["agent"] == "Copilot")
    assert copilot["effort"] == ""


def test_fr14147_get_json_includes_filled_effort(tmp_path: Path):
    path = tmp_path / mc.MODELS_CATALOG_NAME
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "agents": _agents(Jeeves={"model": "grok-4.7", "context": "", "effort": ""}),
                "clis": {
                    "grok-build": {
                        "models": [
                            {
                                "model": "grok-4.7",
                                "contexts": ["256"],
                                "efforts": ["low"],
                            }
                        ]
                    }
                },
            },
            separators=(",", ":"),
        ),
        encoding="utf-8",
    )
    code, raw = mc.handle_models_get(tmp_path)
    assert code == 200
    doc = json.loads(raw.decode("utf-8"))
    jeeves = next(r for r in doc["agents"] if r["agent"] == "Jeeves")
    assert jeeves["effort"] == "low"
    assert jeeves["context"] == "256"


def test_fr14147_priority_row_backfills_empty_effort_context(tmp_path: Path):
    path = tmp_path / mc.MODELS_CATALOG_NAME
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "agents": _agents(
                    Priority={"model": "grok-4.7", "context": "", "effort": ""},
                ),
                "clis": {
                    "grok-build": {
                        "models": [
                            {
                                "model": "grok-4.7",
                                "contexts": ["256", "500"],
                                "efforts": ["low"],
                            }
                        ]
                    }
                },
            },
            separators=(",", ":"),
        ),
        encoding="utf-8",
    )
    priority = next(r for r in mc.load_catalog_file(tmp_path) if r["agent"] == "Priority")
    assert priority["effort"] == "low"
    assert priority["context"] == "256"


def test_fr14147_apply_row_defaults_preserves_nonempty_fields():
    row = {
        "agent": "Jeeves",
        "cli": "Grok Build",
        "model": "grok-4.7",
        "context": "500",
        "effort": "medium",
    }
    out = mc.apply_grok_agent_row_defaults(row, home=None)
    assert out["context"] == "500"
    assert out["effort"] == "medium"