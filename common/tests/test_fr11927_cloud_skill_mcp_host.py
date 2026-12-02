"""FR #11927: cloud seats must point skill-dag MCP at bob-mcp.ntsa.uk (bob.ntsa.uk/mcp 502)."""
from __future__ import annotations

import json
import urllib.error
import urllib.request

import ear_cloud_workers as ecw
import bob_worker as bw
from repo_layout import ROOT


def test_fr11927_dag_mcp_url_matches_worker_constant():
    assert ecw.DAG_MCP_URL == bw.BOB_SKILL_MCP_URL
    assert ecw.DAG_MCP_URL == "https://bob-mcp.ntsa.uk/mcp"


def test_fr11927_job_prompt_names_live_mcp_url():
    prompt = ecw.job_prompt(
        "marchhare-cloud1: FR SimonBarnett/bobiverse#11927",
        "FR",
        "SimonBarnett/bobiverse",
        "11927",
        "#marchhare",
        r"C:\ai\bob\home\cloud-seats\marchhare-cloud1\outbox.txt",
        "marchhare-cloud1",
    )
    assert f"skill-dag at {ecw.DAG_MCP_URL}" in prompt
    assert "at https://bob.ntsa.uk/mcp" not in prompt


def test_fr11927_bob_mcp_host_get_ok():
    """Live check: catalog host answers; legacy path on bob.ntsa.uk may 502."""
    req = urllib.request.Request(
        "https://bob-mcp.ntsa.uk/mcp",
        headers={"Accept": "application/json"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        assert exc.code == 200, body
        return
    doc = json.loads(body)
    assert "list_catalog" in json.dumps(doc).lower()


def test_fr11927_worker_prompt_template_matches_constant():
    template = (ROOT / "bob" / "scripts" / "worker_prompt_template.txt").read_text(
        encoding="utf-8"
    )
    assert bw.BOB_SKILL_MCP_URL in template
    assert "https://bob.ntsa.uk/mcp" not in template