"""Webhook install must not zero agent weights stored in gitjobs."""
from __future__ import annotations

import models_catalog as mc


def _env(monkeypatch, db):
    monkeypatch.setenv("BOB_GITJOBS_SQLITE_PATH", str(db))
    monkeypatch.delenv("BOB_GITJOBS_SERVER", raising=False)
    monkeypatch.delenv("BOB_GITJOBS_CONNECTION_STRING", raising=False)


def _weight(model: str) -> dict:
    return {
        "version": 1,
        "agents": [
            {
                "agent": "Plan",
                "cli": "Grok",
                "model": model,
                "context": "256",
                "effort": "low",
            }
        ],
        "clis": {},
    }


def test_blank_install_catalog_does_not_zero_sql_weights(tmp_path, monkeypatch):
    db = tmp_path / "git.sqlite"
    _env(monkeypatch, db)
    assert mc.save_models_sql(_weight("grok-4.7")) is True
    assert mc.save_models_sql(_weight("")) is True
    loaded = mc._load_models_sql()
    assert loaded is not None
    assert loaded["agents"][0]["model"] == "grok-4.7"


def test_explicit_model_change_still_writes(tmp_path, monkeypatch):
    db = tmp_path / "git.sqlite"
    _env(monkeypatch, db)
    assert mc.save_models_sql(_weight("grok-4.7")) is True
    assert mc.save_models_sql(_weight("grok-4")) is True
    loaded = mc._load_models_sql()
    assert loaded["agents"][0]["model"] == "grok-4"
