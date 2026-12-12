"""FR #14452: Set-BobOwnedRewriteRule must upsert by name, never duplicate owned rules."""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

from repo_layout import REPO

SCRIPT = REPO / "jeeves" / "scripts" / "Install-BobWebhooks.ps1"
PS = shutil.which("powershell") or shutil.which("pwsh")
NEED_PS = pytest.mark.skipif(not PS, reason="powershell or pwsh required")


def _run(site: Path) -> subprocess.CompletedProcess[str]:
    assert PS
    args = [
        PS,
        "-NoProfile",
        "-File",
        str(SCRIPT),
        "-PhysicalPath",
        str(site),
        "-Backend",
        "http://127.0.0.1:7700",
        "-SkipBackendProbe",
    ]
    return subprocess.run(args, capture_output=True, text=True, timeout=120, check=False)


def _report_rule_blocks(cfg: str) -> list[str]:
    pat = r'(?ms)<rule\b(?=[^>]*\bname="BobReportWebhook")[^>]*>.*?</rule>'
    return re.findall(pat, cfg)


@NEED_PS
def test_fr14452_attribute_order_before_name_upserts_not_inserts(tmp_path: Path):
    """IIS often emits stopProcessing before name; installer must still replace in place."""
    site = tmp_path / "irc-ntsa"
    site.mkdir()
    cfg_path = site / "web.config"
    cfg_path.write_text(
        """<?xml version="1.0" encoding="UTF-8"?>
<configuration>
  <system.webServer>
    <rewrite>
      <rules>
        <rule stopProcessing="true" name="BobReportWebhook">
          <match url="^bob/v1/report$" ignoreCase="true" />
          <action type="Rewrite" url="http://127.0.0.1:7700/bob/v1/report" />
        </rule>
      </rules>
    </rewrite>
  </system.webServer>
</configuration>
""",
        encoding="utf-8",
    )
    r1 = _run(site)
    assert r1.returncode == 0, r1.stdout + "\n" + r1.stderr
    body = cfg_path.read_text(encoding="utf-8")
    blocks = _report_rule_blocks(body)
    assert len(blocks) == 1, body
    assert 'name="BobModelsWebhook"' in body


@NEED_PS
def test_fr14452_duplicate_report_rule_collapsed_to_one(tmp_path: Path):
    site = tmp_path / "irc-ntsa"
    site.mkdir()
    dup = """        <rule name="BobReportWebhook" stopProcessing="true">
          <match url="^bob/v1/report$" ignoreCase="true" />
          <action type="Rewrite" url="http://127.0.0.1:7700/bob/v1/report" />
        </rule>
"""
    cfg_path = site / "web.config"
    cfg_path.write_text(
        f"""<?xml version="1.0" encoding="UTF-8"?>
<configuration>
  <system.webServer>
    <rewrite>
      <rules>
{dup}{dup}      </rules>
    </rewrite>
  </system.webServer>
</configuration>
""",
        encoding="utf-8",
    )
    r1 = _run(site)
    assert r1.returncode == 0, r1.stdout + "\n" + r1.stderr
    body = cfg_path.read_text(encoding="utf-8")
    assert len(_report_rule_blocks(body)) == 1, body