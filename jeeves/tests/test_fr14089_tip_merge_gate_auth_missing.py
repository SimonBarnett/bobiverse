"""FR #14089: tip_merge_gate must not NO_INSTALL on HTTP 403 auth=none alone."""
from __future__ import annotations

import sys

from repo_layout import REPO

MON = REPO / "jeeves" / "tools" / "monitor"
sys.path.insert(0, str(MON))

import tip_merge_gate as tmg  # noqa: E402
from _common import EXIT_ERROR, EXIT_FINDING  # noqa: E402


def test_auth_missing_dominated_no_install_pure():
    assert tmg.auth_missing_dominated_no_install(
        verdict="NO_INSTALL",
        reasons=["state_unknown"],
        http_errors=["pr#9788:HTTP 403", "pr#9789:HTTP 403"],
        auth="none",
    )
    assert not tmg.auth_missing_dominated_no_install(
        verdict="NO_INSTALL",
        reasons=["tip_pr_open", "state_unknown"],
        http_errors=["pr#9788:HTTP 403"],
        auth="none",
    )
    assert not tmg.auth_missing_dominated_no_install(
        verdict="NO_INSTALL",
        reasons=["state_unknown"],
        http_errors=["pr#9788:HTTP 403"],
        auth="env",
    )
    assert not tmg.auth_missing_dominated_no_install(
        verdict="NO_INSTALL",
        reasons=["state_unknown"],
        http_errors=["pr#9788:HTTP 429"],
        auth="none",
    )


def test_all_tip_prs_unknown_403_redqueen_repro(monkeypatch):
    """Reproduces monitor intake 2026-12-08: every tip PR unknown from HTTP 403."""

    tip_prs = [9788, 9789, 9829]

    def _fake_live(_repo, _tip, _digests, _children, *, token=""):
        assert not token
        pr_states = {int(n): "unknown" for n in tip_prs}
        http_errors = [f"pr#{n}:HTTP 403" for n in tip_prs]
        return pr_states, {}, http_errors

    monkeypatch.setenv("JEEVES_MONITOR_TIP_MERGE_GATE_TIP_PRS", "9788,9789,9829")
    monkeypatch.setenv("JEEVES_MONITOR_TIP_MERGE_GATE_DIGESTS", "9830")
    monkeypatch.setenv("JEEVES_MONITOR_TIP_MERGE_GATE_CHILDREN", "9830:9831")
    monkeypatch.delenv("JEEVES_MONITOR_TIP_MERGE_GATE_FIXTURE", raising=False)
    monkeypatch.delenv("GH_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("JEEVES_MONITOR_GH_TOKEN", raising=False)
    monkeypatch.setattr(tmg, "_live_fetch", _fake_live)

    payload, code = tmg.check(None)
    assert code == EXIT_ERROR
    assert payload["verdict"] == "AUTH_MISSING"
    assert payload["auth"] == "none"
    assert payload["step"] == 1
    assert payload["fingerprint"] == tmg.TIP_MERGE_AUTH_MISSING_FP
    assert "tip_merge_auth_missing" in payload["reasons"]
    assert payload["verdict"] != "NO_INSTALL"
    assert payload["soft_ok"] is False


def test_open_tip_pr_still_no_install_with_403_mix(monkeypatch):
    def _fake_live(_repo, _tip, _digests, _children, *, token=""):
        return (
            {9788: "open", 9789: "unknown"},
            {},
            ["pr#9789:HTTP 403"],
        )

    monkeypatch.setenv("JEEVES_MONITOR_TIP_MERGE_GATE_TIP_PRS", "9788,9789")
    monkeypatch.setenv("JEEVES_MONITOR_TIP_MERGE_GATE_DIGESTS", "9830")
    monkeypatch.setenv("JEEVES_MONITOR_TIP_MERGE_GATE_CHILDREN", "9830:")
    monkeypatch.delenv("JEEVES_MONITOR_TIP_MERGE_GATE_FIXTURE", raising=False)
    monkeypatch.delenv("GH_TOKEN", raising=False)
    monkeypatch.setattr(tmg, "_live_fetch", _fake_live)

    payload, code = tmg.check(None)
    assert code == EXIT_FINDING
    assert payload["verdict"] == "NO_INSTALL"
    assert "tip_pr_open" in payload["reasons"]