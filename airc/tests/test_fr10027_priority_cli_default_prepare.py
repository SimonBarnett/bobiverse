"""FR #10027 / #10029: default PRIORITY prepare uses vendored CLI (no WINRUN/SOAP)."""
from __future__ import annotations

import inspect
import json
from pathlib import Path

import airc_console as ac
import airc_priority_cli as pcl
import pytest
from repo_layout import ROOT

DOC = ROOT / "airc" / "docs" / "airc-priority-client.md"


INST = {
    "id": "ex-dev",
    "url": "https://prioritydev.example.invalid",
    "company": "live1",
    "user": "tabula",
    "credentialTarget": "PriorityWeb/ex-dev",
    "prepDir": "C:\\priority\\prep",
}


def test_fr10029_doc_records_retired_default_gate():
    text = DOC.read_text(encoding="utf-8")
    assert "### Prepare default (FR #10029)" in text
    assert "Do not change airc prepare **defaults**" not in text
    assert "AIRC_PRIORITY_PREPARE_LEGACY=1" in text
    assert "AIRC_PRIORITY_WCF_PREPARE=1" in text


def test_fr10029_legacy_prepare_gated_behind_env():
    src = inspect.getsource(ac._priority_prepare_exec)
    assert "AIRC_PRIORITY_PREPARE_LEGACY" in src
    assert "_priority_prepare_exec_legacy" in inspect.getsource(ac)


def test_fr10027_prepare_exec_uses_cli_not_winrun(monkeypatch, tmp_path):
    monkeypatch.delenv("AIRC_PRIORITY_PREPARE_LEGACY", raising=False)
    calls: list[dict] = []

    def cli_prepare(**kw):
        calls.append(kw)
        return {"ok": True, "runner": "cli"}

    monkeypatch.setattr(pcl, "run_prepare_via_cli", cli_prepare)
    out = ac._priority_prepare_exec(
        ename="FOO",
        instance=INST,
        path="FORMPREPDRCT2",
        form_prep=True,
        cred_fetcher=lambda t: "FAKE_" + "X",
    )
    assert out.get("ok") is True
    assert calls
    assert calls[0]["ename"] == "FOO"


def test_fr10027_wcf_prepare_disabled_by_default():
    import priority_wcf as wcf

    out = wcf.run_priority_wcf(
        "PRIORITY wcf prepare form WWWSHOWCUST ex-dev",
        passed_password="FAKE_" + "X",
        mode="direct",
    )
    assert out.get("ok") is False
    assert out.get("reason") == "wcf_prepare_disabled"


def test_fr10027_hooks_sdk_exec_is_cli_not_winrun(monkeypatch, tmp_path):
    monkeypatch.delenv("AIRC_PRIORITY_PREPARE_LEGACY", raising=False)
    winrun = {"n": 0}
    monkeypatch.setattr(
        ac,
        "_priority_winrun_formprep",
        lambda **_k: winrun.__setitem__("n", winrun["n"] + 1) or {"ok": True, "runner": "winrun"},
    )
    monkeypatch.setattr(
        pcl,
        "run_prepare_via_cli",
        lambda **_k: {"ok": True, "runner": "cli", "path": "FORMPREPDRCT2"},
    )
    hooks = ac.build_console_prepare_hooks(tmp_path)
    sdk = hooks.get("sdk_exec")
    assert sdk is not None
    out = sdk(
        ename="FOO",
        instance=INST,
        path="FORMPREPDRCT2",
        form_prep=True,
        exec_type="F",
    )
    assert out.get("runner") == "cli"
    assert winrun["n"] == 0


def test_fr10027_legacy_env_restores_winrun(monkeypatch, tmp_path):
    monkeypatch.setenv("AIRC_PRIORITY_PREPARE_LEGACY", "1")
    called = {"winrun": 0}

    def fake_winrun(**_k):
        called["winrun"] += 1
        return {"ok": True, "runner": "winrun", "path": "FORMPREPDRCT2"}

    monkeypatch.setattr(ac, "_priority_winrun_formprep", fake_winrun)
    out = ac._priority_prepare_exec(
        ename="FOO",
        instance=INST,
        form_prep=True,
        cred_fetcher=lambda t: "FAKE_" + "X",
    )
    assert out.get("runner") == "winrun"
    assert called["winrun"] == 1


def test_fr10027_cli_missing_no_fallback(monkeypatch, tmp_path):
    monkeypatch.delenv("AIRC_PRIORITY_PREPARE_LEGACY", raising=False)
    monkeypatch.delenv("AIRC_PRIORITY_CLI_MJS", raising=False)
    import airc_priority as ap

    monkeypatch.setattr(ap, "resolve_priority_worker_dir", lambda *_a, **_k: None)
    monkeypatch.delenv("AIRC_PRIORITY_CLI_MJS", raising=False)
    out = pcl.run_prepare_via_cli(
        ename="X",
        instance=INST,
        form_prep=True,
        cred_fetcher=lambda t: "FAKE_" + "X",
        install_root=tmp_path,
    )
    assert out.get("ok") is False
    assert out.get("reason") in ("cli_missing", "priority_mcp_pin_missing")