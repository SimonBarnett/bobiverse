"""FR #14056: install_provenance_lag monitor files machine-pinned install FR."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from repo_layout import REPO

MON = REPO / "jeeves" / "tools" / "monitor"
sys.path.insert(0, str(MON))

import install_provenance_lag as ipl  # noqa: E402


def test_file_install_builds_intake_title_body(monkeypatch):
    calls: list[list[str]] = []

    def fake_run(cmd, **kwargs):
        calls.append(list(cmd))
        class _P:
            returncode = 0
            stdout = "filed ok"
            stderr = ""

        return _P()

    monkeypatch.setattr(ipl, "resolve_report_script", lambda: Path("Report.ps1"))
    monkeypatch.setattr(ipl, "intake_cooldown_ok", lambda *a, **k: True)
    monkeypatch.setattr(ipl, "mark_intake_filed", lambda *a, **k: None)
    scripts = REPO / "common" / "scripts"
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    monkeypatch.setattr(ipl.subprocess, "run", fake_run)

    out = ipl.file_install_provenance_lag_issue(
        "marchhare",
        product="bob",
        behind_n=148,
        threshold=50,
        fingerprint="install_sha_behind_tip:marchhare:148",
        driver="bob:manifest_behind",
        sources=[{"product": "bob", "root": r"C:\ai\bob"}],
    )
    assert out["ok"] is True
    assert calls
    flat = calls[0]
    assert "-DedupeKey" in flat
    assert "install_sha_behind_tip:marchhare:148" in flat
    body_idx = flat.index("-Body") + 1
    body = flat[body_idx]
    assert body.startswith("require_machine: marchhare")
    title_idx = flat.index("-Title") + 1
    assert "marchhare" in flat[title_idx]
    assert "148 commits behind" in flat[title_idx]


def test_finding_fixture_includes_filing_key(tmp_path, monkeypatch):
    fixture = tmp_path / "lag.json"
    fixture.write_text(
        json.dumps({"machine": "flamingo", "behind_n": 2506, "threshold": 50}),
        encoding="utf-8",
    )
    monkeypatch.setenv("JEEVES_INSTALL_PROVENANCE_LAG_FIXTURE", str(fixture))
    monkeypatch.setattr(
        ipl,
        "file_install_provenance_lag_issue",
        lambda *a, **k: {"ok": True, "machine": "flamingo", "skipped": "test"},
    )
    payload, code = ipl.check(None)
    assert code == 1
    assert "filing" in payload
    assert payload["filing"].get("ok") is True