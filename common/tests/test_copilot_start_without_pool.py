"""Start Copilot seats from the stored target. Token failure on a job sets !copilot 0."""
from __future__ import annotations

from pathlib import Path

import bob_copilot as bc
import ear_copilot_seat as ecs
import ear_copilot_workers as ecw


def test_tick_starts_when_pool_unknown(tmp_path: Path, monkeypatch):
    install = tmp_path / "install"
    home = tmp_path / "home"
    install.mkdir()
    home.mkdir()
    bc.store_copilot_count(install, 1, home=home)
    launched: list[str] = []

    def launch(**kw):
        launched.append(kw["nick"])

        class _T:
            def is_alive(self):
                return True

        return _T()

    sup = ecw.CopilotSupervisor(
        machine="redqueen",
        install_root=install,
        home=home,
        launch_seat=launch,
        models_fetcher=lambda: ("gpt-test", ""),
    )
    monkeypatch.setattr(sup, "allowance_ok", lambda: False)
    monkeypatch.setattr(ecw, "connected_copilot_nicks", lambda _m: [])
    started = sup.tick()
    assert started == ["redqueen-copilot1"]
    assert launched == ["redqueen-copilot1"]


def test_exhausted_job_sets_copilot_zero(tmp_path: Path, monkeypatch):
    install = tmp_path / "install"
    home = tmp_path / "home"
    install.mkdir()
    home.mkdir()
    bc.store_copilot_count(install, 2, home=home)
    monkeypatch.setattr(ecs.ecw, "note_copilot_busy", lambda *a, **k: None)
    monkeypatch.setattr(ecs.ecw_cloud, "append_seat_outbox", lambda *a, **k: None)
    monkeypatch.setattr(ecs.ecw_cloud, "decide_assign", lambda _p: "ack")
    monkeypatch.setattr(ecs.ecw_cloud, "ack_line", lambda *a: "ACK FR owner/repo#1")
    monkeypatch.setattr(ecs.ecw_cloud, "nack_line", lambda *a: "NACK FR owner/repo#1")
    monkeypatch.setattr(ecs, "build_dispatch_body", lambda *a, **k: {})
    monkeypatch.setattr(ecs.cd, "tasks_api_path", lambda repo: f"/repos/{repo}/tasks")

    result = ecs.dispatch_copilot_job(
        {"task": "FR", "repo": "owner/repo", "num": "1"},
        nick="redqueen-copilot1",
        model="gpt-test",
        shop="#redqueen",
        install_root=install,
        home=home,
        post=lambda path, payload: {"status": 429, "message": "quota exceeded"},
    )
    assert result["status"] == "exhausted"
    assert bc.active_seat_target(install) == 0
