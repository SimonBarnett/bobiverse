"""FR #12340: resync purge must not drop wanted MRB rows on ledger stamp alone."""
from __future__ import annotations

import gitclaim


def test_purge_with_home_and_want_bypasses_stale_ledger_mrb_done(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    gitclaim.stamp_mrb_done(tmp_path, "o/a", "#99")
    doc = {
        "v": 1,
        "unaccepted": [
            {
                "repo": "o/a",
                "task": "MRB",
                "id": "#99",
                "seq": 1,
                "ts": "t",
                "line": "",
                "url": "https://github.com/o/a/pull/99",
                "offered_to": "marchhare-1",
            }
        ],
        "accepted": [],
        "done": [],
    }
    want = {gitclaim._job_key("o/a", "MRB", "#99")}

    def pr_exists(repo: str, num: str) -> bool:
        return repo == "o/a" and str(num).lstrip("#") == "99"

    n = gitclaim._purge_dead_mrb_unaccepted(
        doc,
        pr_exists=pr_exists,
        home=tmp_path,
        want=want,
        open_pulls={"o/a": {"#99"}},
        fetched_repos={"o/a"},
    )
    assert n == 0
    assert doc["unaccepted"][0].get("offered_to") == "marchhare-1"
    assert doc["unaccepted"][0].get("ts") == "t"


def test_purge_with_home_without_want_still_drops_stale_ledger_when_no_pr_checker(
    tmp_path, monkeypatch
):
    """Without want bypass, ledger + home still purges when pr_exists is omitted."""
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    gitclaim.stamp_mrb_done(tmp_path, "o/a", "#99")
    doc = {
        "v": 1,
        "unaccepted": [
            {
                "repo": "o/a",
                "task": "MRB",
                "id": "#99",
                "seq": 1,
                "ts": "t",
                "url": "https://github.com/o/a/pull/99",
            }
        ],
        "accepted": [],
        "done": [],
    }
    n = gitclaim._purge_dead_mrb_unaccepted(
        doc,
        home=tmp_path,
        open_pulls={"o/a": {"#99"}},
        fetched_repos={"o/a"},
    )
    assert n == 1
    assert doc["unaccepted"] == []