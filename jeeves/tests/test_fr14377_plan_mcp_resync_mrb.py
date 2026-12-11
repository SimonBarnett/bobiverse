"""FR #14377: plan-mcp harvest-lesson tips must resync/heal as MRB rows."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import chair_health as ch
import gitclaim
from repo_layout import REPO

MON = REPO / "jeeves" / "tools" / "monitor"
sys.path.insert(0, str(MON))
sys.path.insert(0, str(REPO / "common" / "scripts"))

import open_pr_mrb_missing as opmm  # noqa: E402

PLAN_MCP = "SimonBarnett/plan-mcp"


def test_fr14377_default_resync_includes_plan_mcp():
    assert PLAN_MCP in ch.DEFAULT_RESYNC_REPOS
    assert PLAN_MCP in ch.DEFAULT_MEDIUM_FOCUS_REPOS


def _plan_mcp_lesson_pr(n: int = 322):
    return {
        "number": n,
        "title": (
            "lesson(harvest-agent-skills): Before a warm-start build, check toolchain"
        ),
        "body": (
            "Target skill book: `harvest-agent-skills`.\n\n"
            "## Lesson\n- check SDK before compile\n"
        ),
        "html_url": f"https://github.com/{PLAN_MCP}/pull/{n}",
        "state": "open",
        "draft": False,
        "merged": False,
        "user": {"login": "u"},
        "head": {"ref": "intake/in_test", "sha": "abc"},
        "labels": [{"name": "harvest-lesson"}, {"name": "via-intake"}],
        "base": {"ref": "main", "repo": {"full_name": PLAN_MCP}},
    }


def test_fr14377_resync_enqueues_plan_mcp_lesson(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {"v": 1, "unaccepted": [], "accepted": [], "done": []},
    )

    def _fetch(url: str):
        if "/pulls" in url and "state=closed" not in url:
            return [_plan_mcp_lesson_pr(322)]
        if "/issues" in url:
            return []
        return []

    res = gitclaim.resync_from_github(tmp_path, [PLAN_MCP], fetch_json=_fetch)
    assert res.get("ok") is True
    rows = gitclaim.load_unaccepted(tmp_path)
    mrb = [r for r in rows if r.get("task") == "MRB" and r.get("id") == "#322"]
    assert len(mrb) == 1
    assert "pull/322" in str(mrb[0].get("url") or "")


def test_fr14377_heal_enqueues_plan_mcp_lesson(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {"v": 1, "unaccepted": [], "accepted": [], "done": []},
    )
    pulls = [_plan_mcp_lesson_pr(322)]
    before = gitclaim.list_open_prs_missing_mrb(
        pulls, {"unaccepted": []}, repo=PLAN_MCP
    )
    assert len(before) == 1
    out = gitclaim.heal_open_prs_missing_mrb(tmp_path, pulls, repo=PLAN_MCP)
    assert out["ok"] is True
    assert out["added"] == 1
    assert out["missing_after"] == 0


def test_fr14377_monitor_heal_plan_mcp_lesson(monkeypatch, tmp_path):
    (tmp_path / "queue.json").write_text(
        json.dumps({"v": 1, "unaccepted": [], "accepted": [], "done": []}),
        encoding="utf-8",
    )
    fixture = tmp_path / "pulls.json"
    fixture.write_text(
        json.dumps({"repo": PLAN_MCP, "pulls": [_plan_mcp_lesson_pr(322)]}),
        encoding="utf-8",
    )
    monkeypatch.setenv("JEEVES_OPEN_PR_MRB_MISSING_FIXTURE", str(fixture))
    args = SimpleNamespace(
        chair_home=str(tmp_path),
        digest_home="",
        dry_run=False,
        heal=True,
        heal_dry_run=False,
    )
    payload, code = opmm.check(args)
    assert code == 0, payload
    assert payload["ok"] is True
    assert payload["missing_count"] == 0