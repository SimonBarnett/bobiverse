"""FR #14436: cloud seats compose SeatWorker MEF instead of agent.cmd."""
from __future__ import annotations

import json
from pathlib import Path

import ear_cloud_workers as ecw
from repo_layout import ROOT

SRC = ROOT / "common" / "scripts" / "ear_cloud_workers.py"


def test_fr14436_source_has_mef_helpers():
    text = SRC.read_text(encoding="utf-8")
    assert "def resolve_seat_worker_host" in text
    assert "def cloud_mef_block_reason" in text
    assert "def cloud_mef_job_prompt" in text
    assert "seat-worker-host" in text
    assert "no_cloud_host" in text
    assert "no_cloud_key" in text
    assert "resolve_agent_cmd" not in text.split("launcher=\"seat-worker-host\"")[0].split("def run_one_seat")[1]


def test_fr14436_cloud_mef_prompt_omits_done_outbox():
    p = ecw.cloud_mef_job_prompt(
        "nick: FR SimonBarnett/bobiverse#14436",
        "FR",
        "SimonBarnett/bobiverse",
        "14436",
        nick="redqueen-cursor2",
    )
    assert "DONE FR" not in p
    assert "PRIVMSG" not in p
    assert "do not append DONE, NACK, or GIVEUP yourself" in p
    assert "skill-dag" in p


def test_fr14436_block_reason_requires_host_and_key(tmp_path):
    install = tmp_path / "bob"
    install.mkdir()
    assert ecw.cloud_mef_block_reason(install) == "no_cloud_host"
    host_dir = install / "seat-worker-host"
    host_dir.mkdir()
    (host_dir / "seat-worker-host.exe").write_bytes(b"MZ")
    assert ecw.cloud_mef_block_reason(install) == "no_cloud_key"
    key = install / "config" / "cursor.api.key"
    key.parent.mkdir(parents=True)
    key.write_text("k\n", encoding="utf-8")
    assert ecw.cloud_mef_block_reason(install) == ""


def test_fr14436_job_config_writes_prompt_path(tmp_path):
    run_dir = tmp_path / "run"
    prompt = run_dir / "prompt.txt"
    prompt.parent.mkdir(parents=True)
    prompt.write_text("hello", encoding="utf-8")
    cfg = ecw.write_cloud_mef_job_config(
        run_dir,
        task="FR",
        repo="SimonBarnett/bobiverse",
        num="14436",
        model="composer-2.5",
        prompt_path=prompt,
    )
    doc = json.loads(cfg.read_text(encoding="utf-8"))
    assert doc["model"] == "composer-2.5"
    assert doc["promptPath"] == str(prompt)
    assert doc["mcpServers"][0]["name"] == ecw.DAG_MCP_NAME


def test_fr14436_assign_path_uses_mef_not_cursor_worker_argv():
    text = SRC.read_text(encoding="utf-8")
    run_body = text.split("def run_one_seat", 1)[1]
    before_host_launcher = run_body.split('launcher="seat-worker-host"', 1)[0]
    assert "cloud_mef_worker_argv" in before_host_launcher
    assert "cursor_worker_argv" not in before_host_launcher


def test_fr14436_seat_worker_projects_exist():
    base = ROOT / "bob" / "dotnet"
    assert (base / "SeatWorker.Host" / "Bobiverse.SeatWorker.Host.csproj").is_file()
    assert (base / "SeatWorker.CloudCursor" / "CloudCursorWorker.cs").is_file()
    src = (base / "SeatWorker.CloudCursor" / "CloudCursorWorker.cs").read_text(encoding="utf-8")
    assert "api.cursor.com/v1/agents" in src
    assert "no_cloud_key" in src