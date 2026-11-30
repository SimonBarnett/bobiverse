"""FR #10323: Cursor seats use per-seat USERPROFILE so cli-config.json writes do not EPERM race."""
from __future__ import annotations

import json
from pathlib import Path

import bob_worker as bw


def test_prepare_seat_cursor_home_seeds_cli_config(tmp_path, monkeypatch):
    machine = tmp_path / "machine-profile"
    machine.mkdir()
    src_cfg = machine / ".cursor" / "cli-config.json"
    src_cfg.parent.mkdir(parents=True)
    src_cfg.write_text(
        json.dumps({"selectedModel": {"modelId": "composer-1"}}, indent=2),
        encoding="utf-8",
    )
    monkeypatch.setenv("USERPROFILE", str(machine))
    home = bw.prepare_seat_cursor_home(tmp_path / "run")
    dest = home / ".cursor" / "cli-config.json"
    assert dest.is_file()
    data = json.loads(dest.read_text(encoding="utf-8"))
    assert data["selectedModel"]["modelId"] == "composer-1"
    assert (home / "AppData" / "Local").is_dir()


def test_prepare_seat_cursor_home_keeps_existing_config(tmp_path, monkeypatch):
    machine = tmp_path / "machine-profile"
    machine.mkdir()
    src_cfg = machine / ".cursor" / "cli-config.json"
    src_cfg.parent.mkdir(parents=True)
    src_cfg.write_text('{"selectedModel":{"modelId":"old"}}', encoding="utf-8")
    monkeypatch.setenv("USERPROFILE", str(machine))
    run = tmp_path / "run"
    first = bw.prepare_seat_cursor_home(run)
    (first / ".cursor" / "cli-config.json").write_text(
        '{"selectedModel":{"modelId":"seat-local"}}', encoding="utf-8"
    )
    second = bw.prepare_seat_cursor_home(run)
    assert json.loads((second / ".cursor" / "cli-config.json").read_text())["selectedModel"][
        "modelId"
    ] == "seat-local"


def test_describe_agent_child_launch_cursor_sets_seat_profile(tmp_path, monkeypatch):
    worker = tmp_path / "worker"
    worker.mkdir()
    (worker / ".grok" / "skills").mkdir(parents=True)
    run = tmp_path / "run"
    run.mkdir()
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    out = bw.describe_agent_child_launch(
        kind="cursor",
        mode="agent",
        cwd=worker,
        run_dir=run,
        machine="testhost",
        nick="testhost-1",
        agent_exe=str(tmp_path / "agent.cmd"),
        prompt="hi",
    )
    prof = Path(out["env"]["USERPROFILE"])
    assert prof.name == bw.AGENT_CURSOR_HOME_DIR
    assert prof.parent == run
    assert (prof / ".cursor").is_dir()