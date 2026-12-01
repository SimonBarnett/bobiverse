"""FR #10027: airc_priority_cli adapter unit tests."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import airc_priority_cli as pcl
import pytest
from repo_layout import ROOT

MJS = ROOT / "airc/priority-worker/vendor/priority-mcp/bin/priority-wcf.mjs"
SECRET = "FAKE_" + "SECRET"


def test_fr10027_op_not_allowed_no_spawn():
    calls = []

    def fake_run(*_a, **_k):
        calls.append(1)
        raise AssertionError("should not spawn")

    out = pcl.run_priority_cli(
        verb="form",
        op="new",
        instance_id="x",
        instance={"id": "x", "credentialTarget": "t"},
        cred_fetcher=lambda _t: SECRET,
        process_runner=fake_run,
    )
    assert out["reason"] == "cli_op_not_allowed"
    assert not calls


def test_fr10027_cli_bad_json():
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setenv("AIRC_PRIORITY_CLI_MJS", str(MJS))

    def fake_run(argv, **_k):
        class P:
            stdout = "not-json\n"
            stderr = ""
            returncode = 0

        return P()

    out = pcl.run_priority_cli(
        verb="form",
        op="columns",
        instance_id="ex",
        instance={"id": "ex", "credentialTarget": "t"},
        cred_fetcher=lambda _t: SECRET,
        process_runner=fake_run,
    )
    assert out["reason"] in ("cli_bad_json", "cli_bad_envelope")
    monkeypatch.undo()


def test_fr10027_password_not_in_argv(monkeypatch):
    monkeypatch.setenv("AIRC_PRIORITY_CLI_MJS", str(MJS))
    seen: list[list[str]] = []

    def fake_run(argv, **kw):
        seen.append(list(argv))
        assert SECRET not in json.dumps(kw.get("input") or "")
        assert SECRET not in " ".join(argv)
        class P:
            stdout = json.dumps({"ok": True, "errors": []})
            stderr = ""
            returncode = 0

        return P()

    inst = {"id": "ex", "credentialTarget": "PriorityWeb/ex"}
    out = pcl.run_priority_cli(
        verb="prepare",
        op="form",
        instance_id="ex",
        instance=inst,
        cred_fetcher=lambda _t: SECRET,
        extra_kv={"name": "FOO"},
        process_runner=fake_run,
    )
    assert out.get("ok") is True
    assert seen
    monkeypatch.delenv("AIRC_PRIORITY_CLI_MJS", raising=False)


def test_fr10027_parse_cli_command():
    p = pcl.parse_priority_cli_command("id=deadbeef PRIORITY form columns instance=ex form=ORDERS")
    assert p is not None
    assert p["verb"] == "form"
    assert p["op"] == "columns"
    assert p["kv"]["instance"] == "ex"


def test_fr10027_cli_timeout():
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setenv("AIRC_PRIORITY_CLI_MJS", str(MJS))

    def fake_run(*_a, **_k):
        raise subprocess.TimeoutExpired(cmd="node", timeout=1)

    out = pcl.run_priority_cli(
        verb="form",
        op="columns",
        instance_id="ex",
        instance={"id": "ex", "credentialTarget": "t"},
        cred_fetcher=lambda _t: SECRET,
        process_runner=fake_run,
    )
    assert out["reason"] == "cli_timeout"
    monkeypatch.undo()