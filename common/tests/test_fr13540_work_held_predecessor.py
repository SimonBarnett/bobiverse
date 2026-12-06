"""FR #13540: /gitlocal/work omits a child of a held predecessor."""
from __future__ import annotations

import gitjobs_http


def _rows():
    return [
        {
            "repo": "SimonBarnett/priority-mcp",
            "task": "FR",
            "issue_id": "#875",
            "title": "child of held digest",
            "depends_on": ["SimonBarnett/priority-mcp#863"],
        },
        {
            "repo": "SimonBarnett/priority-mcp",
            "task": "FR",
            "issue_id": "#880",
            "title": "child of unheld digest",
            "depends_on": ["SimonBarnett/priority-mcp#870"],
        },
        {
            "repo": "SimonBarnett/priority-mcp",
            "task": "FR",
            "issue_id": "#998",
            "title": "no predecessor",
            "depends_on": [],
        },
    ]


def _patch_list(monkeypatch, rows, held, known, lookup):
    monkeypatch.setattr(gitjobs_http, "_list", lambda *a, **k: rows)
    monkeypatch.setattr(gitjobs_http, "_open_keys", lambda *a, **k: set())
    monkeypatch.setattr(gitjobs_http, "_focus_ranks", lambda *a, **k: {})
    monkeypatch.setattr(gitjobs_http, "_held_open_keys", lambda *a, **k: (held, known))
    monkeypatch.setattr(gitjobs_http, "_github_issue_held", lookup)


def test_work_list_drops_child_of_held_predecessor(monkeypatch):
    def lookup(key):
        return key == "simonbarnett/priority-mcp#863"

    _patch_list(monkeypatch, _rows(), set(), set(), lookup)
    out = gitjobs_http._work_list(None, "sqlite", {"include_blocked": "1"})
    assert [row["issue_id"] for row in out] == ["#880", "#998"]


def test_work_list_keeps_child_of_unheld_open_predecessor(monkeypatch):
    _patch_list(monkeypatch, _rows(), set(), set(), lambda key: False)
    out = gitjobs_http._work_list(None, "sqlite", {})
    assert [row["issue_id"] for row in out] == ["#875", "#880", "#998"]


def test_work_list_uses_sql_hold_and_skips_github(monkeypatch):
    def lookup(_key):
        raise AssertionError("github")

    held = {"simonbarnett/priority-mcp#863"}
    _patch_list(monkeypatch, _rows(), held, held | {"simonbarnett/priority-mcp#870"}, lookup)
    out = gitjobs_http._work_list(None, "sqlite", {})
    assert [row["issue_id"] for row in out] == ["#880", "#998"]


def test_closed_predecessor_in_sql_does_not_gate(monkeypatch):
    def lookup(_key):
        raise AssertionError("github")

    known = {"simonbarnett/priority-mcp#863", "simonbarnett/priority-mcp#870"}
    _patch_list(monkeypatch, _rows(), set(), known, lookup)
    out = gitjobs_http._work_list(None, "sqlite", {})
    assert [row["issue_id"] for row in out] == ["#875", "#880", "#998"]


def test_row_held_open_treats_on_hold_label():
    row = {
        "repo": "SimonBarnett/priority-mcp",
        "bucket": "unaccepted",
        "row_state": "open",
        "payload": {"labels": [{"name": "on-hold"}]},
    }
    assert gitjobs_http._row_held_open(row) is True


def test_row_held_open_ignores_closed_and_done():
    held = {"repo": "SimonBarnett/priority-mcp", "bucket": "unaccepted", "row_state": "open", "payload": {"labels": ["hold"]}}
    assert gitjobs_http._row_held_open(held) is True
    closed = dict(held, row_state="closed")
    assert gitjobs_http._row_held_open(closed) is False
    done = dict(held, bucket="done")
    assert gitjobs_http._row_held_open(done) is False
    plain = dict(held, payload={"labels": ["feature-request"]})
    assert gitjobs_http._row_held_open(plain) is False


def test_github_issue_held_reads_open_hold_label(monkeypatch):
    gitjobs_http._held_cache.clear()

    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b'{"state":"open","labels":[{"name":"hold"}]}'

    monkeypatch.setattr(gitjobs_http, "urlopen", lambda *a, **k: _Resp())
    assert gitjobs_http._github_issue_held("simonbarnett/priority-mcp#863") is True
    gitjobs_http._held_cache.clear()


def test_github_issue_held_closed_is_not_held(monkeypatch):
    gitjobs_http._held_cache.clear()

    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b'{"state":"closed","labels":[{"name":"hold"}]}'

    monkeypatch.setattr(gitjobs_http, "urlopen", lambda *a, **k: _Resp())
    assert gitjobs_http._github_issue_held("simonbarnett/bobiverse#9143") is False
    gitjobs_http._held_cache.clear()


def test_github_issue_held_fails_closed(monkeypatch):
    gitjobs_http._held_cache.clear()

    def _boom(*_a, **_k):
        raise OSError("down")

    monkeypatch.setattr(gitjobs_http, "urlopen", _boom)
    assert gitjobs_http._github_issue_held("simonbarnett/priority-mcp#863") is True
    gitjobs_http._held_cache.clear()
