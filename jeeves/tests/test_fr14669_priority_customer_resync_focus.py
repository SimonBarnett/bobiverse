"""FR #14669: github resync unions priority-customer repos into focus low + resync list."""
from __future__ import annotations

from pathlib import Path

import chair_health as ch
import focus_ignore as fi
import priority_customer as pc


CUST = "SimonBarnett/toray"
OTHER = "SimonBarnett/wetherby"


def test_ensure_adds_low_focus_for_topic_repos(tmp_path: Path):
    pc.save_topic_repos(tmp_path, [CUST, OTHER])
    added = ch.ensure_priority_customer_focus(tmp_path, topic_repos={CUST, OTHER})
    assert added == 2
    doc = fi.load_focus(tmp_path)
    assert fi.repo_priority(doc, CUST) == fi.NAMED_PRIORITY["low"]
    assert fi.repo_priority(doc, OTHER) == fi.NAMED_PRIORITY["low"]


def test_ensure_does_not_overwrite_operator_medium(tmp_path: Path):
    pc.save_topic_repos(tmp_path, [CUST])
    fi.handle_focus_cmd(tmp_path, f"medium {CUST}")
    added = ch.ensure_priority_customer_focus(tmp_path, topic_repos={CUST})
    assert added == 0
    doc = fi.load_focus(tmp_path)
    assert fi.repo_priority(doc, CUST) == fi.NAMED_PRIORITY["medium"]


def test_ensure_does_not_overwrite_stronger_focus(tmp_path: Path):
    pc.save_topic_repos(tmp_path, [CUST])
    fi.handle_focus_cmd(tmp_path, f"high {CUST}")
    added = ch.ensure_priority_customer_focus(tmp_path, topic_repos={CUST})
    assert added == 0
    doc = fi.load_focus(tmp_path)
    pr = fi.repo_priority(doc, CUST)
    assert pr is not None and pr < fi.NAMED_PRIORITY["low"]


def test_ensure_merges_topic_repos_into_resync_list(tmp_path: Path):
    pc.save_topic_repos(tmp_path, [CUST, OTHER])
    ch.ensure_priority_customer_focus(tmp_path, topic_repos={CUST, OTHER})
    text = (tmp_path / ch.RESYNC_REPOS_NAME).read_text(encoding="utf-8")
    assert CUST in text
    assert OTHER in text


def test_resync_cycle_discovers_customer_after_topic_refresh(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    path = tmp_path / ch.RESYNC_REPOS_NAME
    path.write_text("# only fleet\nSimonBarnett/bobiverse\n", encoding="utf-8")

    def fetch(url, force_refresh=False):
        if "search/repositories" in url and "priority-customer" in url:
            return {"items": [{"full_name": CUST}]}
        if "/user/repos" in url:
            return []
        return {}

    res = ch.resync_cycle(
        tmp_path,
        token="t",
        ignored=[],
        fetch_json=fetch,
        essential=True,
    )
    assert res.get("note") != "no repos"
    synced = {str(r).lower() for r in (res.get("repos") or [])}
    assert CUST.lower() in synced
    doc = fi.load_focus(tmp_path)
    assert fi.repo_priority(doc, CUST) == fi.NAMED_PRIORITY["low"]


def test_discover_repos_includes_customer_in_focus_without_configured_list(tmp_path: Path):
    pc.save_topic_repos(tmp_path, [CUST])
    ch.ensure_priority_customer_focus(tmp_path, topic_repos={CUST})
    # strict focus with only bobiverse in config; customer must still discover via focus.
    (tmp_path / ch.RESYNC_REPOS_NAME).write_text(
        "SimonBarnett/bobiverse\n",
        encoding="utf-8",
    )
    got = ch.discover_repos(tmp_path, {"simonbarnett"}, lambda u: [], ignored=())
    assert CUST in got