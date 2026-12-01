"""FR #11403: Copilot is digest/snapshot-only; TipForm, Status, and hover omit paint."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HOVER = ROOT / "tray" / "src" / "Public" / "Get-BobTrayHover.ps1"
WATCH = ROOT / "tray" / "tools" / "Watch-BobTray.ps1"
STATUS = ROOT / "tray" / "dialogs" / "BobStatus.cs"
DOCS = ROOT / "docs" / "bob-tray-dialogs.md"
PS = os.environ.get("BOB_TEST_POWERSHELL") or "powershell.exe"


def _txt(p: Path) -> str:
    return p.read_text(encoding="utf-8-sig")


def test_fr11403_rebuild_has_no_copilot_family():
    w = _txt(WATCH)
    sec = w[w.index("function Rebuild-BobTrayTiles") : w.index("Atomic swap on the TipForm")]
    assert "Family 'copilot'" not in sec
    assert "CopilotPool" not in sec
    assert "CopilotLine" not in sec
    assert "CopilotTaskLines" not in sec
    assert "FR #11403" in w


def test_fr11403_status_render_omits_copilot_section():
    cs = _txt(STATUS)
    render = cs.split("public int Render(Graphics g)", 1)[1].split("protected override", 1)[0]
    assert 'Section(g, y, "Copilot"' not in render
    assert "paintCopilot" not in render
    assert "CopilotTaskLines" not in render
    assert "CopilotLine" in cs  # snapshot parse retained


def test_fr11403_docs_pin():
    assert "FR #11403" in _txt(DOCS)


@pytest.mark.skipif(os.name != "nt" or not PS, reason="Windows PowerShell")
def test_fr11403_catalog_excludes_copilot():
    script = f"""
. '{HOVER}'
$d = ConvertFrom-Json @'
{{
  "copilot": {{ "remaining": 33, "state": "ok", "tasks": [{{"model":"x","working_on":"y"}}] }},
  "machines": {{ "flamingo": {{ "pcent": {{ "opencode-go": 55 }}, "xai_weekly": {{ "remaining_pct": 80 }} }} }}
}}
'@
$rows = @(Get-BobTrayDigestPoolCatalog -Digest $d -MachineId flamingo)
[ordered]@{{
  ids = @($rows | ForEach-Object {{ [string]$_.id }})
}} | ConvertTo-Json -Compress
"""
    data = json.loads(
        subprocess.run(
            [PS, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
            capture_output=True,
            text=True,
            timeout=90,
            check=True,
        ).stdout.strip().splitlines()[-1]
    )
    assert "copilot" not in [str(x).lower() for x in data["ids"]]


def test_fr11403_hover_keeps_export_without_jobs_paint():
    h = _txt(HOVER)
    assert "copilot_task_lines" in h
    assert "Format-BobCopilotTaskLines" in h
    block = h[h.index("$copilotPoolObj =") : h.index("$digestPoolCatalog =")]
    assert "FR #11403" in block
    assert "jobLines = @(('  {0}' -f $copilotLine))" not in block
    assert "ctBlock" not in block