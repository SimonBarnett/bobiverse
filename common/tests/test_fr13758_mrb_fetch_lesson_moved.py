"""MRB #13758: MOVED harvest tips to job-mrb + bob-worker (intake in_ens_5213f7b4d72a, in_ens_7f4d63f25fc3)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
JOB_MRB = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
WORKER = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-worker" / "SKILL.md"
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
FETCH_TIP = "<!-- harvest-tip:intake-in_ens_5213f7b4d72a"
FETCH_NEEDLE = "sparse-clone under `BOB_JOB_WORKTREE_BASE`"
AGENT_TIP = "<!-- harvest-tip:intake-in_ens_7f4d63f25fc3"
AGENT_NEEDLE = "agent-host.exe` beside `grok`"


def test_fr13758_fetch_lesson_contiguous_in_job_mrb():
    text = JOB_MRB.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count("intake-in_ens_5213f7b4d72a") == 1
    start = text.index(FETCH_TIP)
    window = text[start : start + max(600, len(FETCH_NEEDLE) + 120)]
    assert FETCH_NEEDLE in window
    assert "pull/<N>/head" in window or "refs/pull/<N>/head" in window


def test_fr13758_agent_host_lesson_contiguous_in_worker():
    text = WORKER.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count("intake-in_ens_7f4d63f25fc3") == 1
    start = text.index(AGENT_TIP)
    window = text[start : start + max(400, len(AGENT_NEEDLE) + 80)]
    assert AGENT_NEEDLE in window
    assert "MCP bootstrap" in window


def test_fr13758_wrong_book_harvest_absent():
    h = HARVEST.read_text(encoding="utf-8")
    assert "intake-in_ens_5213f7b4d72a" not in h
    assert "intake-in_ens_7f4d63f25fc3" not in h
    assert FETCH_NEEDLE not in h
    assert "agent-host.exe beside grok" not in h
