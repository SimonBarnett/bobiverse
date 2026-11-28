"""FR #10153: refresh and http listener merge shipped Copilot into models-valid-combos.json."""
from __future__ import annotations

import json
from pathlib import Path

import models_catalog as mc
import models_refresh as mr
from bobcallback import handle_request, seed_models_valid_combos
from repo_layout import REPO

SEED = REPO / "common" / "defaults" / "models-valid-combos.seed.json"

COPILOT_SEED_IDS = (
    "claude-haiku-4.5",
    "claude-sonnet-4.6",
    "claude-opus-4.6",
    "gpt-5.2-codex",
    "gpt-5.3-codex",
    "gpt-5.4",
    "claude-sonnet-4.5",
    "claude-opus-4.5",
)


def _seed_catalog(home: Path) -> None:
    doc = {"version": 1, "agents": mc.default_agent_rows(), "clis": {}}
    home.mkdir(parents=True, exist_ok=True)
    (home / mc.MODELS_CATALOG_NAME).write_text(json.dumps(doc), encoding="utf-8")


def _combos_without_copilot(home: Path) -> None:
    raw = json.loads(SEED.read_text(encoding="utf-8"))
    doc = {
        "version": 1,
        "clis": {k: raw["clis"][k] for k in ("grok", "cursor", "opencode")},
    }
    (home / mc.MODELS_VALID_COMBOS_NAME).write_text(
        json.dumps(doc, indent=2) + "\n",
        encoding="utf-8",
    )


def test_fr10153_refresh_merges_shipped_copilot_rows(tmp_path: Path) -> None:
    _seed_catalog(tmp_path)
    _combos_without_copilot(tmp_path)
    cat_before = mc.load_valid_combos(tmp_path)
    assert "copilot" not in cat_before.clis

    ctl = mr.ModelsRefreshController(
        tmp_path,
        listers={
            "grok": lambda: ["grok-4.7"],
            "cursor": lambda: ["gpt-5"],
            "opencode": lambda: ["opencode/gpt-5"],
        },
    )
    code, _body = ctl.handle(b"")
    assert code == 200

    cat = mc.load_valid_combos(tmp_path)
    assert "copilot" in cat.clis
    models = {r.model for r in cat.clis["copilot"]}
    for mid in COPILOT_SEED_IDS:
        assert mid in models

    code_g, body = handle_request(
        "GET",
        mc.MODELS_PATH,
        {},
        b"",
        "127.0.0.1",
        tmp_path,
        allow_ips={"127.0.0.1"},
    )
    assert code_g == 200
    doc = json.loads(body.decode("utf-8"))
    copilot_models = doc["clis"]["Copilot"]["models"]
    assert "claude-haiku-4.5" in copilot_models


def test_fr10153_serve_path_seeds_valid_combos(tmp_path: Path) -> None:
    _combos_without_copilot(tmp_path)
    seed_models_valid_combos(tmp_path)
    cat = mc.load_valid_combos(tmp_path)
    assert "copilot" in cat.clis
    assert any(r.model == "claude-haiku-4.5" for r in cat.clis["copilot"])