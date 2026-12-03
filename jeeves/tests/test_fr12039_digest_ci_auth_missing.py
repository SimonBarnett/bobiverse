"""FR #12039: digest_ci_gate must not BLOCK on HTTP 403 auth=none alone."""
from __future__ import annotations

import sys

from repo_layout import REPO

MON = REPO / "jeeves" / "tools" / "monitor"
sys.path.insert(0, str(MON))

import digest_ci_gate as dcg  # noqa: E402
from _common import EXIT_ERROR  # noqa: E402


def test_auth_missing_dominated_block_pure():
    assert dcg.auth_missing_dominated_block(
        verdict="BLOCK_DIGEST_CI",
        reasons=["state_unknown"],
        http_errors=["issue#9837:HTTP 403", "issue#9838:HTTP 403"],
        auth="none",
    )
    assert not dcg.auth_missing_dominated_block(
        verdict="BLOCK_DIGEST_CI",
        reasons=["digest_child_open", "state_unknown"],
        http_errors=["issue#9837:HTTP 403"],
        auth="none",
    )
    assert not dcg.auth_missing_dominated_block(
        verdict="BLOCK_DIGEST_CI",
        reasons=["state_unknown"],
        http_errors=["issue#9837:HTTP 403"],
        auth="env",
    )
    assert not dcg.auth_missing_dominated_block(
        verdict="BLOCK_DIGEST_CI",
        reasons=["state_unknown"],
        http_errors=["issue#9837:HTTP 429"],
        auth="none",
    )
    assert dcg.auth_missing_dominated_block(
        verdict="BLOCK_DIGEST_CI",
        reasons=["state_unknown"],
        http_errors=["issue#9837:HTTP 401", "issue#9838:HTTP 403"],
        auth="none",
    )


def test_all_children_unknown_403_returns_exit_error(monkeypatch):
    digests = (9001,)
    children = {9001: (9002, 9003)}

    def _fake_live(_repo, _digests, _children, *, token=""):
        assert not token
        return (
            {9001: "closed", 9002: "unknown", 9003: "unknown"},
            ["issue#9002:HTTP 403", "issue#9003:HTTP 403"],
        )

    monkeypatch.setenv("JEEVES_MONITOR_DIGEST_CI_GATE_DIGESTS", "9001")
    monkeypatch.setenv("JEEVES_MONITOR_DIGEST_CI_GATE_CHILDREN", "9001:9002|9003")
    monkeypatch.delenv("JEEVES_MONITOR_DIGEST_CI_GATE_FIXTURE", raising=False)
    monkeypatch.delenv("GH_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.setattr(dcg, "_live_fetch", _fake_live)

    payload, code = dcg.check(None)
    assert code == EXIT_ERROR
    assert payload["verdict"] == "AUTH_MISSING"
    assert payload["fingerprint"] == dcg.DIGEST_CI_AUTH_MISSING_FP
    assert payload["open_children"] == []
    assert "digest_ci_auth_missing" in payload["reasons"]
    assert payload["soft_ok"] is False


def test_open_child_still_blocks_on_403_mix(monkeypatch):
    def _fake_live(_repo, _digests, _children, *, token=""):
        return (
            {9001: "closed", 9002: "open", 9003: "unknown"},
            ["issue#9003:HTTP 403"],
        )

    monkeypatch.setenv("JEEVES_MONITOR_DIGEST_CI_GATE_DIGESTS", "9001")
    monkeypatch.setenv("JEEVES_MONITOR_DIGEST_CI_GATE_CHILDREN", "9001:9002|9003")
    monkeypatch.delenv("JEEVES_MONITOR_DIGEST_CI_GATE_FIXTURE", raising=False)
    monkeypatch.delenv("GH_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.setattr(dcg, "_live_fetch", _fake_live)

    payload, code = dcg.check(None)
    assert code == 1
    assert payload["verdict"] == "BLOCK_DIGEST_CI"
    assert payload["open_children"] == [9002]


def test_github_token_sets_auth_env(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.setenv("GH_TOKEN", "test-token-not-used")
    assert dcg._github_token() == ("test-token-not-used", "env")