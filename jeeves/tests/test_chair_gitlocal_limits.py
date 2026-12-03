"""Chair process: no snapshot write, no token-pool read, GitHub resync stays on /gitlocal."""
from __future__ import annotations

import json
from pathlib import Path

import bobreport
import gitclaim
import jeeves_chair_limits as limits


def test_chair_save_skips_snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr(limits, "running_as_jeeves_chair", lambda: True)
    bobreport.save_digest(tmp_path, bobreport.empty_digest())
    assert not (tmp_path / "digest.json").exists()


def test_chair_resync_uses_gitlocal_not_github(tmp_path, monkeypatch):
    monkeypatch.setattr(limits, "running_as_jeeves_chair", lambda: True)

    monkeypatch.setattr(gitclaim, "fetch_gitlocal_work", lambda: [{"repo": "SimonBarnett/bobiverse", "task": "FR"}])
    out = gitclaim.resync_from_github(tmp_path, ["SimonBarnett/bobiverse"])
    assert out["source"] == "gitlocal"
    assert out["ok"] is True
    assert out["work"] == 1


def test_ear_still_writes_snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr(limits, "running_as_jeeves_chair", lambda: False)
    bobreport.save_digest(tmp_path, bobreport.empty_digest())
    doc = json.loads((tmp_path / "digest.json").read_text(encoding="utf-8"))
    assert isinstance(doc, dict)
