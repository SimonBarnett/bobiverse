"""FR #11988: cloud worktrees seed skill-dag MCP before agent.cmd session start."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import bob_worker as bw
import ear_cloud_workers as ecw

_GIT_ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@t",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@t",
}


def _init_repo(path: Path) -> None:
    subprocess.run(["git", "init"], cwd=path, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "--allow-empty", "-m", "seed"],
        cwd=path,
        check=True,
        capture_output=True,
        env=_GIT_ENV,
    )


def test_fr11988_prepare_seat_workspace_writes_mcp_and_approval(tmp_path: Path):
    repo = tmp_path / "bobiverse"
    repo.mkdir()
    _init_repo(repo)
    subprocess.run(
        ["git", "branch", "-M", "main"],
        cwd=repo,
        check=True,
        capture_output=True,
    )
    wt = repo.parent / "cloud-worktrees" / "flamingo-cloud1-11988"
    wt.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["git", "-C", str(repo), "worktree", "add", "--detach", str(wt), "HEAD"],
        check=True,
        capture_output=True,
    )
    seat_home = tmp_path / "seat-profile"
    seat_home.mkdir()

    path = ecw.prepare_seat_workspace(
        str(repo),
        "flamingo-cloud1",
        "11988",
        mcp_home=str(seat_home),
    )
    assert path.endswith("flamingo-cloud1-11988")
    mcp = Path(path) / ".cursor" / "mcp.json"
    assert mcp.is_file()
    doc = json.loads(mcp.read_text(encoding="utf-8"))
    assert doc["mcpServers"]["skill-dag"]["url"] == ecw.DAG_MCP_URL
    ident = bw.cursor_mcp_approval_id(path, doc["mcpServers"]["skill-dag"])
    approvals = json.loads(
        (
            seat_home
            / ".cursor"
            / "projects"
            / bw.cursor_project_slug(path)
            / "mcp-approvals.json"
        ).read_text(encoding="utf-8")
    )
    assert ident in approvals


def test_fr11988_build_launch_puts_cursor_mcp_on_git_root(tmp_path: Path):
    repo = tmp_path / "repo"
    worker = repo / "worker"
    worker.mkdir(parents=True)
    _init_repo(repo)
    run = tmp_path / "run"
    run.mkdir()
    spec = bw.build_launch(
        "cursor",
        "agent",
        str(worker),
        "prompt",
        r"C:\fake\agent.cmd",
        run,
        session_id="aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
    )
    mcp_key = str(repo / ".cursor" / "mcp.json")
    assert mcp_key in spec.files
    assert str(worker / ".cursor" / "mcp.json") not in spec.files