# -*- coding: utf-8 -*-
"""FR #11814: gitlocal_mcp_forward monitor + walrus Install-BobWebhooks WinRM helper."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from repo_layout import REPO

MON = REPO / "jeeves" / "tools" / "monitor"
SCRIPTS = REPO / "jeeves" / "scripts"
INVOKE = SCRIPTS / "Invoke-JeevesMonitorCheck.ps1"
WINRM = SCRIPTS / "Install-BobWebhooksWalrusWinRm.ps1"
WEB_ROUTES = (
    REPO
    / "jeeves"
    / ".grok"
    / "skills"
    / "bobiverse-jeeves-agent-web-routes"
    / "SKILL.md"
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
    assert len(payload["findings"]) >= 2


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