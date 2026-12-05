# -*- coding: utf-8 -*-
"""FR #11814 / #13199: gitlocal_mcp_forward + BobDagMcp heal + WinRM helpers."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from repo_layout import REPO

MON = REPO / "jeeves" / "tools" / "monitor"
SCRIPTS = REPO / "jeeves" / "scripts"
INVOKE = SCRIPTS / "Invoke-JeevesMonitorCheck.ps1"
WINRM = SCRIPTS / "Install-BobWebhooksWalrusWinRm.ps1"
DAG_MCP = SCRIPTS / "Start-BobDagMcp.ps1"
DAG_WINRM = SCRIPTS / "Start-BobDagMcpWalrusWinRm.ps1"
WEB_ROUTES = (
    REPO
    / "jeeves"
    / ".grok"
    / "skills"
    / "bobiverse-jeeves-agent-web-routes"
    / "SKILL.md"
)
MONITOR_START = (
    REPO / "jeeves" / ".grok" / "skills" / "monitor-start" / "SKILL.md"
)


@pytest.fixture()
def gmf():
    import sys

    sys.path.insert(0, str(MON))
    import gitlocal_mcp_forward as mod  # noqa: E402

    return mod


def test_fr11814_classify_gitlocal_iis_404(gmf):
    html = (
        "<!DOCTYPE html><title>404 - File or directory not found.</title>"
        "<h2>404 - File or directory not found.</h2>"
    )
    row = gmf.classify_route(
        "https://bob.ntsa.uk/gitlocal",
        404,
        html,
        backend_ok=gmf._GITLOCAL_BACKEND_OK,
        route="gitlocal",
    )
    assert row["iis_html_404"] is True
    assert row["reached_backend"] is False


def test_fr11814_classify_gitlocal_403_backend(gmf):
    row = gmf.classify_route(
        "https://bob.ntsa.uk/gitlocal",
        403,
        '{"error":"peer"}',
        backend_ok=gmf._GITLOCAL_BACKEND_OK,
        route="gitlocal",
    )
    assert row["reached_backend"] is True
    assert row["iis_html_404"] is False


def test_fr11814_classify_mcp_502_gateway(gmf):
    row = gmf.classify_route(
        "https://bob.ntsa.uk/mcp",
        502,
        "",
        backend_ok=gmf._MCP_BACKEND_OK,
        route="mcp",
    )
    assert row["bad_gateway"] is True
    assert row["reached_backend"] is False


def test_fr11814_classify_mcp_200_discovery(gmf):
    row = gmf.classify_route(
        "https://bob.ntsa.uk/mcp",
        200,
        '{"name":"bob"}',
        backend_ok=gmf._MCP_BACKEND_OK,
        route="mcp",
    )
    assert row["reached_backend"] is True


def test_fr11814_check_fixture_finding(tmp_path, monkeypatch, gmf):
    fixture = tmp_path / "routes.json"
    fixture.write_text(
        json.dumps(
            {
                "gitlocal": {
                    "http_status": 404,
                    "body": "<!DOCTYPE html><title>404 - File or directory not found.</title>",
                    "url": "https://bob.ntsa.uk/gitlocal",
                },
                "mcp": {
                    "http_status": 502,
                    "body": "",
                    "url": "https://bob.ntsa.uk/mcp",
                },
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("JEEVES_GITLOCAL_MCP_FORWARD_FIXTURE", str(fixture))
    payload, code = gmf.check(None)
    assert code == gmf.EXIT_FINDING
    assert payload["ok"] is False
    assert "Install-BobWebhooks" in payload["remediation"]
    assert "13199" in payload["remediation"] or "BobDagMcp" in payload["remediation"]
    assert "bob_dag_mcp_down" in payload.get("fingerprints", [])
    assert len(payload["findings"]) >= 2
    # Fixture path must not attempt live heal.
    assert payload.get("heal") in ({}, None) or not payload.get("heal")


def test_fr11814_invoke_check_lists_gitlocal_mcp_forward():
    text = INVOKE.read_text(encoding="utf-8-sig")
    assert "gitlocal_mcp_forward" in text


def test_fr11814_winrm_script_documents_si_yes_and_rules():
    text = WINRM.read_text(encoding="utf-8-sig")
    assert "11814" in text
    assert "BobGitlocalWebhook" in text
    assert "BobMcpWebhook" in text
    assert "-SiYes" in text
    assert "Install-BobWebhooks.ps1" in text


def test_fr11814_web_routes_skill_remediation():
    t = WEB_ROUTES.read_text(encoding="utf-8")
    assert "Install-BobWebhooks.ps1" in t
    assert "BobGitlocalWebhook" in t
    assert "BobMcpWebhook" in t


def test_fr13199_auto_heal_env_default_on(gmf):
    assert gmf.auto_heal_bob_dag_mcp_enabled({"BOB_DAG_MCP_AUTO": ""}) is True
    assert gmf.auto_heal_bob_dag_mcp_enabled({"BOB_DAG_MCP_AUTO": "1"}) is True
    assert gmf.auto_heal_bob_dag_mcp_enabled({"BOB_DAG_MCP_AUTO": "0"}) is False


def test_fr13199_heal_local_no_task(monkeypatch, gmf):
    class _R:
        returncode = 0
        stdout = "no_task\n"
        stderr = ""

    monkeypatch.setattr(gmf.subprocess, "run", lambda *a, **k: _R())
    monkeypatch.setattr(gmf.sys, "platform", "win32")
    out = gmf.heal_bob_dag_mcp_local()
    assert out["token"] == "no_task"
    assert out["ok"] is False


def test_fr13199_heal_prefers_winrm_when_no_local_task(monkeypatch, gmf):
    monkeypatch.setattr(
        gmf,
        "heal_bob_dag_mcp_local",
        lambda: {"ok": False, "token": "no_task", "actions": ["no_task"]},
    )
    monkeypatch.setattr(
        gmf,
        "heal_bob_dag_mcp_walrus_winrm",
        lambda: {"ok": True, "rc": 0, "json": {"ok": True}},
    )
    out = gmf.heal_bob_dag_mcp()
    assert out["mode"] == "winrm"
    assert out["ok"] is True


def test_fr13199_start_bob_dag_mcp_script_shipped():
    text = DAG_MCP.read_text(encoding="utf-8-sig")
    assert "127.0.0.1:7711" in text
    assert "list_catalog" in text
    assert "get_skill" in text
    assert "bob.ntsa.uk" in text


def test_fr13199_winrm_helper_documents_task():
    text = DAG_WINRM.read_text(encoding="utf-8-sig")
    assert "13199" in text
    assert "BobDagMcp" in text
    assert "Start-ScheduledTask" in text
    assert "CredMan" in text or "CredRead" in text


def test_fr13199_monitor_start_mentions_bob_dag_heal():
    t = MONITOR_START.read_text(encoding="utf-8")
    assert "13199" in t or "BobDagMcp" in t