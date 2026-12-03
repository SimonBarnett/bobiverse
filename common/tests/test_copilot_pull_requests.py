"""Copilot task payloads put the pull on pull_requests, a list."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import ear_copilot_seat as seat  # noqa: E402


def test_pull_ref_from_pull_requests_list():
    info = {
        "state": "completed",
        "html_url": "https://github.com/SimonBarnett/bobiverse/issues/12840",
        "pull_requests": [
            {"number": 13000, "html_url": "https://github.com/SimonBarnett/bobiverse/pull/13000"}
        ],
    }
    assert seat.pull_ref_from_task(info, "SimonBarnett/bobiverse") == (
        "SimonBarnett/bobiverse",
        13000,
    )


def test_pull_ref_from_github_search(monkeypatch):
    def fake_api(method, path, token=None):
        assert method == "GET"
        assert "head%3Acopilot%2Ffr-12840" in path
        return {"items": [{"html_url": "https://github.com/SimonBarnett/bobiverse/pull/13000"}]}, 200

    monkeypatch.setattr(seat, "github_api", fake_api)
    monkeypatch.setattr(seat, "_github_token", lambda root: "t")
    assert seat.pull_ref_from_github(
        "SimonBarnett/bobiverse", "FR", "12840", install_root=".",
    ) == ("SimonBarnett/bobiverse", 13000)
