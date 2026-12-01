"""FR #11391: GET /bob/v1/models clis are Grok Build + Copilot (union Grok+Cursor ids)."""
from __future__ import annotations

import json
from pathlib import Path

import models_catalog as mc
import models_refresh as mr
from bobcallback import handle_request

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "grok_build_catalog_model_ids.json"
SEED = Path(__file__).resolve().parents[2] / "common" / "defaults" / "models-valid-combos.seed.json"


def _write_combos(home: Path, clis: dict) -> None:
    (home / mc.MODELS_VALID_COMBOS_NAME).write_text(
        json.dumps({"version": 1, "clis": clis}),
        encoding="utf-8",
    )


def test_fr11391_fixture_locks_public_keys_and_model_union():
    spec = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert spec["public_cli_keys"] == ["Grok Build", "Copilot"]
    seed = json.loads(SEED.read_text(encoding="utf-8"))
    seed_union = sorted(
        {
            r["model"]
            for cli in ("grok", "cursor")
            for r in seed["clis"][cli]
        }
    )
    assert sorted(spec["grok_build_model_ids"]) == seed_union


def test_fr11391_get_nested_clis_grok_build_and_copilot_only(tmp_path: Path):
    _write_combos(
        tmp_path,
        {
            "grok": [
                {
                    "model": "grok-fixture-a",
                    "contexts": ["256"],
                    "efforts": ["high"],
                }
            ],
            "cursor": [
                {"model": "cursor-fixture-x", "contexts": [], "efforts": []},
            ],
            "copilot": [
                {"model": "claude-haiku-4.5", "contexts": [], "efforts": []},
            ],
        },
    )
    code, body = handle_request(
        "GET",
        mc.MODELS_PATH,
        {},
        b"",
        "127.0.0.1",
        tmp_path,
        allow_ips={"127.0.0.1"},
    )
    assert code == 200
    doc = json.loads(body.decode("utf-8"))
    clis = doc["clis"]
    assert set(clis.keys()) == {"Grok Build", "Copilot"}
    assert "Grok" not in clis and "Cursor" not in clis and "Opencode" not in clis
    gb = clis["Grok Build"]["models"]
    assert set(gb.keys()) == {"grok-fixture-a", "cursor-fixture-x"}
    assert gb["grok-fixture-a"]["contexts"]["256"]["efforts"] == ["high"]
    assert gb["cursor-fixture-x"]["contexts"] == {}


def test_fr11391_refresh_writes_grok_build_not_legacy_clis(tmp_path: Path):
    (tmp_path / mc.MODELS_CATALOG_NAME).write_text(
        json.dumps({"version": 1, "agents": mc.default_agent_rows(), "clis": {}}),
        encoding="utf-8",
    )
    ctl = mr.ModelsRefreshController(
        tmp_path,
        listers={
            "grok": lambda: ["new-g", "old-g"],
            "cursor": lambda: ["new-c"],
        },
        clock=lambda: 1000.0,
        rate_window_s=0.0,
    )
    code, raw = ctl.handle(b"")
    assert code == 200
    payload = json.loads(raw)
    assert mc.GROK_BUILD_CATALOG_KEY in payload["clis"]
    assert "grok" not in payload["clis"]
    assert "cursor" not in payload["clis"]
    assert "opencode" not in payload["clis"]
    stored = json.loads((tmp_path / mc.MODELS_CATALOG_NAME).read_text(encoding="utf-8"))
    store_clis = stored["clis"]
    assert mc.GROK_BUILD_CATALOG_KEY in store_clis
    assert "grok" not in store_clis and "cursor" not in store_clis
    ids = [m["model"] for m in store_clis[mc.GROK_BUILD_CATALOG_KEY]["models"]]
    assert set(ids) == {"new-g", "old-g", "new-c"}


def test_fr11391_seed_union_matches_fixture_after_get(tmp_path: Path):
    mc.ensure_valid_combos_seeded(tmp_path, seed_path=SEED)
    code, body = mc.handle_models_get(tmp_path)
    assert code == 200
    doc = json.loads(body)
    spec = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert set(doc["clis"].keys()) == set(spec["public_cli_keys"])
    gb_ids = sorted(doc["clis"]["Grok Build"]["models"].keys())
    assert gb_ids == sorted(spec["grok_build_model_ids"])