"""FR #11806: Install-BobWebhooks forwards /gitlocal and /mcp to BobCallback."""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

from repo_layout import REPO

SCRIPT = REPO / "jeeves" / "scripts" / "Install-BobWebhooks.ps1"
SKILL = (
    REPO
    / "jeeves"
    / ".grok"
    / "skills"
    / "bobiverse-jeeves-agent-web-routes"
    / "SKILL.md"
)
PS = shutil.which("powershell") or shutil.which("pwsh")
NEED_PS = pytest.mark.skipif(not PS, reason="powershell or pwsh required")

NEW_RULES = ("BobGitlocalWebhook", "BobMcpWebhook")


def _install_text() -> str:
    raw = SCRIPT.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("ascii")
    return text


def test_fr11806_install_script_ascii_and_rule_names():
    text = _install_text()
    for name in NEW_RULES:
        assert f'name="{name}"' in text, name
        assert name in text
    assert "BobOwnedRuleNames" in text
    for name in NEW_RULES:
        assert f"'{name}'" in text.split("BobOwnedRuleNames", 1)[1], name


def test_fr11806_rewrite_patterns_match_public_paths():
    text = _install_text()
    gl = re.search(
        r'<rule name="BobGitlocalWebhook"[^>]*>\s*<match url="([^"]+)"',
        text,
    )
    assert gl, "BobGitlocalWebhook match missing"
    gl_rx = re.compile(gl.group(1), re.IGNORECASE)
    assert gl_rx.match("gitlocal")
    assert gl_rx.match("gitlocal/work")
    assert gl_rx.match("gitlocal/notes")
    assert not gl_rx.match("bob/v1/git")

    mcp = re.search(
        r'<rule name="BobMcpWebhook"[^>]*>\s*<match url="([^"]+)"',
        text,
    )
    assert mcp, "BobMcpWebhook match missing"
    mcp_rx = re.compile(mcp.group(1), re.IGNORECASE)
    assert mcp_rx.match("mcp")
    assert not mcp_rx.match("bob/v1/models")


def test_fr11806_rewrite_actions_target_backend():
    text = _install_text()
    assert "gitlocal{R:1}" in text
    assert "mcp{R:1}" in text


def test_fr11806_web_routes_skill_documents_rules():
    raw = SKILL.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    t = raw.decode("utf-8")
    assert "BobGitlocalWebhook" in t
    assert "BobMcpWebhook" in t
    assert "BobGitcustWebhook" in t
    assert "/gitlocal" in t
    assert "`/mcp`" in t or "| `/mcp`" in t


@NEED_PS
def test_fr11806_idempotent_webconfig_insert(tmp_path: Path):
    site = tmp_path / "irc-ntsa"
    site.mkdir()
    args = [
        PS,
        "-NoProfile",
        "-File",
        str(SCRIPT),
        "-PhysicalPath",
        str(site),
        "-SkipBackendProbe",
    ]
    r1 = subprocess.run(args, capture_output=True, text=True, timeout=120, check=False)
    assert r1.returncode == 0, r1.stdout + r1.stderr
    body1 = (site / "web.config").read_text(encoding="utf-8")
    for name in NEW_RULES:
        assert body1.count(f'name="{name}"') == 1, name
    r2 = subprocess.run(args, capture_output=True, text=True, timeout=120, check=False)
    assert r2.returncode == 0, r2.stdout + r2.stderr
    body2 = (site / "web.config").read_text(encoding="utf-8")
    assert body1 == body2