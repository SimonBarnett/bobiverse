"""MRB #14410: hostile pins for FR #14405 focus MERGEABLE MRB heal."""

from __future__ import annotations

import inspect
from pathlib import Path

import chair_health as ch
import gitclaim


def test_mrb14410_default_resync_includes_jeeves_mcp():
    assert "SimonBarnett/jeeves-mcp" in ch.DEFAULT_RESYNC_REPOS


def test_mrb14410_resync_heal_prefers_live_pull_snapshot_over_catalog():
    src = inspect.getsource(gitclaim.resync_from_github)
    assert "focus_pull_heal" in src
    assert "if frepo in focus_pull_heal:" in src
    assert "focus_pull_heal.get(frepo) or focus_catalog_pulls" not in src


def test_mrb14410_dual_304_invalidate_documented_in_gitclaim():
    root = Path(__file__).resolve().parents[2]
    text = (root / "common" / "scripts" / "gitclaim.py").read_text(encoding="utf-8")
    assert "FR #14405" in text
    assert "invalidate_repo_list_etags" in text


def test_mrb14410_focus_pull_heal_key_set_even_when_prs_empty():
    """Hostile: focus repos always record focus_pull_heal (empty list blocks catalog heal)."""
    src = inspect.getsource(gitclaim.resync_from_github)
    assert "focus_pull_heal[repo] = list(prs)" in src
    heal = inspect.getsource(gitclaim.resync_from_github)
    assert "if frepo in focus_pull_heal:" in heal
    assert "if not pulls_snap:" in heal


def test_mrb14410_open_catalog_skips_titleless_skipped_resync(tmp_path, monkeypatch):
    """Hostile: titleless skipped_resync catalog stubs must not heal as open PRs."""
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    import stuck_job_sweep as sjs

    sjs.write_open_catalog(
        tmp_path,
        [
            {
                "repo": "SimonBarnett/jeeves-mcp",
                "id": "#55",
                "kind": "pr",
                "rule": "skipped_resync",
                "title": "",
                "draft": False,
            },
            {
                "repo": "SimonBarnett/jeeves-mcp",
                "id": "#56",
                "kind": "pr",
                "title": "lesson(harvest): real open tip",
                "draft": False,
            },
        ],
    )
    blobs = gitclaim._open_catalog_pull_blobs_for_repo(
        tmp_path, "SimonBarnett/jeeves-mcp"
    )
    nums = {b["number"] for b in blobs}
    assert 55 not in nums
    assert 56 in nums


def test_mrb14410_push_idle_only_after_mrb_heal_added():
    """Hostile: idle offer feed must stay inside mrb_heal_added guard (FR #14405)."""
    src = inspect.getsource(gitclaim.resync_from_github)
    idx = src.index("mrb_heal_added")
    tail = src[idx : idx + 900]
    assert "if mrb_heal_added:" in tail
    assert "push_idle_offers_via_chair_outbox" in tail
    assert tail.index("if mrb_heal_added:") < tail.index("push_idle_offers_via_chair_outbox")