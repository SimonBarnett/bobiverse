"""FR #11418: TipForm/Status digest rows open github.com issue or pull URLs."""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HOVER = ROOT / "tray" / "src" / "Public" / "Get-BobTrayHover.ps1"
STATUS_CS = ROOT / "tray" / "dialogs" / "BobStatus.cs"
COMMON_CS = ROOT / "tray" / "dialogs" / "BobDialogsCommon.cs"
WATCH = ROOT / "tray" / "tools" / "Watch-BobTray.ps1"
DOCS = ROOT / "docs" / "bob-tray-dialogs.md"
PS = os.environ.get("BOB_TEST_POWERSHELL") or "powershell.exe"


def _ps(script: str) -> str:
    from winps51 import env_for_powershell_exe

    r = subprocess.run(
        [PS, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
        capture_output=True,
        text=True,
        timeout=90,
        env=env_for_powershell_exe(),
    )
    assert r.returncode == 0, (r.stdout or "") + (r.stderr or "")
    return (r.stdout or "").strip()


@pytest.mark.skipif(os.name != "nt" or not PS, reason="Windows PowerShell")
def test_fr11418_split_markdown_issue_link():
    line = (
        "FR SimonBarnett/bobiverse[#11105]"
        "(https://github.com/SimonBarnett/bobiverse/issues/11105) 3m"
    )
    script = f"""
. '{HOVER}'
$segs = @(Split-BobTrayDigestLinkSegments -Line '{line}')
$segs | ConvertTo-Json -Compress
"""
    raw = _ps(script).splitlines()[-1]
    segs = json.loads(raw)
    assert any(s.get("url", "").endswith("/issues/11105") for s in segs)
    joined = "".join(s["text"] for s in segs)
    assert "[#11105]" not in joined
    assert "(https://github.com" not in joined


@pytest.mark.skipif(os.name != "nt" or not PS, reason="Windows PowerShell")
def test_fr11418_split_mrb_pull_link():
    line = (
        "MRB SimonBarnett/bobiverse[#11014]"
        "(https://github.com/SimonBarnett/bobiverse/pull/11014)"
    )
    script = f"""
. '{HOVER}'
$segs = @(Split-BobTrayDigestLinkSegments -Line '{line}')
$segs | ConvertTo-Json -Compress
"""
    segs = json.loads(_ps(script).splitlines()[-1])
    assert any("/pull/11014" in (s.get("url") or "") for s in segs)


@pytest.mark.skipif(os.name != "nt" or not PS, reason="Windows PowerShell")
def test_fr11418_plain_repo_num_resolves_issue_url():
    script = f"""
. '{HOVER}'
$segs = @(Split-BobTrayDigestLinkSegments -Line 'FR o/r#5 idle')
$segs | ConvertTo-Json -Compress
"""
    segs = json.loads(_ps(script).splitlines()[-1])
    assert any(s.get("url", "").endswith("/issues/5") for s in segs)


@pytest.mark.skipif(os.name != "nt" or not PS, reason="Windows PowerShell")
def test_fr11418_idle_line_stays_plain():
    script = f"""
. '{HOVER}'
$segs = @(Split-BobTrayDigestLinkSegments -Line 'marchhare-1: idle')
$segs | ConvertTo-Json -Compress
"""
    raw = json.loads(_ps(script).splitlines()[-1])
    segs = raw if isinstance(raw, list) else [raw]
    assert len(segs) == 1
    assert not segs[0].get("url")


def test_fr11418_status_cs_wires_digest_link_paint():
    src = STATUS_CS.read_text(encoding="utf-8")
    assert "FR #11418" in src or "ParseDigestTextSegments" in src
    assert "DrawDigestTextLine" in src
    assert "TryOpenGithubUrl" in COMMON_CS.read_text(encoding="utf-8")
    worker_draw = src[src.index("foreach (string line in r.Lines)") : src.index("foreach (string line in r.Lines)") + 200]
    assert "DrawDigestTextLine" in worker_draw


def test_fr11418_watch_uses_digest_text_helper():
    w = WATCH.read_text(encoding="utf-8-sig")
    assert "Add-BobTrayDigestTextLines" in w
    assert "FR #11418" in w


def test_fr11418_docs_mention_clickable_digest_rows():
    text = DOCS.read_text(encoding="utf-8")
    assert "11418" in text or "github.com" in text.lower() and "hyperlink" in text.lower()