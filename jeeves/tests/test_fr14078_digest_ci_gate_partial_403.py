"""FR #14078: partial GitHub 403 with auth=none must not BLOCK_DIGEST_CI.

Reproduces monitor intake on redqueen: parent digests closed, early children
closed, tail children unknown from HTTP 403, open_children=[].
"""
from __future__ import annotations

import sys

from repo_layout import REPO

MON = REPO / "jeeves" / "tools" / "monitor"
sys.path.insert(0, str(MON))

import digest_ci_gate as dcg  # noqa: E402
from _common import EXIT_ERROR, EXIT_FINDING  # noqa: E402


def test_partial_403_closed_digest_tail_unknown_auth_missing(monkeypatch):
    """FR #14078 acceptance: EXIT 2 AUTH_MISSING, never BLOCK from state_unknown alone."""

    closed_early = {9831, 9832, 8775, 8777, 8778}
    fail_tail = {9833, 9835, 9837, 9838, 9882}

    def _fake_live(_repo, _digests, _children, *, token=""):
        assert not token
        issue_states: dict[int, str] = {9830: "closed", 9148: "closed"}
        http_errors: list[str] = []
        for n in closed_early:
            issue_states[int(n)] = "closed"
        for n in fail_tail:
            issue_states[int(n)] = "unknown"
            http_errors.append(f"issue#{n}:HTTP 403")
        return issue_states, http_errors

    monkeypatch.setenv(
        "JEEVES_MONITOR_DIGEST_CI_GATE_CHILDREN",
        "9830:9831|9832|9833|9835|9837|9838|9882;9148:8775|8777|8778",
    )
    monkeypatch.setenv("JEEVES_MONITOR_DIGEST_CI_GATE_DIGESTS", "9830,9148")
    monkeypatch.delenv("JEEVES_MONITOR_DIGEST_CI_GATE_FIXTURE", raising=False)
    monkeypatch.delenv("GH_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("JEEVES_MONITOR_GH_TOKEN", raising=False)
    monkeypatch.setattr(dcg, "_live_fetch", _fake_live)

    payload, code = dcg.check(None)
    assert code == EXIT_ERROR
    assert payload["verdict"] == "AUTH_MISSING"
    assert payload["auth"] == "none"
    assert payload["open_children"] == []
    assert payload["digests"]["9830"] == "closed"
    assert payload["digests"]["9148"] == "closed"
    assert payload["verdict"] != "BLOCK_DIGEST_CI"
    assert payload["soft_ok"] is False


def test_partial_403_with_confirmed_open_child_still_blocks(monkeypatch):
    def _fake_live(_repo, _digests, _children, *, token=""):
        return (
            {9830: "closed", 9148: "closed", 9831: "open", 9833: "unknown"},
            ["issue#9833:HTTP 403"],
        )

    monkeypatch.setenv("JEEVES_MONITOR_DIGEST_CI_GATE_DIGESTS", "9830")
    monkeypatch.setenv("JEEVES_MONITOR_DIGEST_CI_GATE_CHILDREN", "9830:9831|9833")
    monkeypatch.delenv("JEEVES_MONITOR_DIGEST_CI_GATE_FIXTURE", raising=False)
    monkeypatch.delenv("GH_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.setattr(dcg, "_live_fetch", _fake_live)

    payload, code = dcg.check(None)
    assert code == EXIT_FINDING
    assert payload["verdict"] == "BLOCK_DIGEST_CI"
    assert 9831 in payload["open_children"]
