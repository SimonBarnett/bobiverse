# FR #14466: Install-BobWebhooks.ps1 rewrites /bob/v1/report/ws for digest websocket (idempotent).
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

_EXISTING = (
    "BobReportWebhook",
    "BobReportWsWebhook",
    "BobDigestWebhook",
    "BobGitWebhook",
    "BobIntakeWebhook",
    "BobJiraWebhook",
    "BobHoursWebhook",
    "BobJeevesAppliance",
)


def _run_install(physical: Path, *, what_if: bool = False, backend: str = "http://127.0.0.1:7700") -> subprocess.CompletedProcess:
    args = [
        PS,
        "-NoProfile",
        "-File",
        str(SCRIPT),
        "-PhysicalPath",
        str(physical),
        "-Backend",
        backend,
        "-SkipBackendProbe",
    ]
    if what_if:
        args.append("-WhatIf")
    return subprocess.run(args, capture_output=True, text=True, timeout=120, check=False)


def test_fr14466_script_pins_report_ws_rule_and_ascii():
    raw = SCRIPT.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("ascii")
    assert 'name="BobReportWsWebhook"' in text
    assert 'url="^bob/v1/report/ws$"' in text
    assert "/bob/v1/report/ws" in text
    assert text.count("BobReportWsWebhook") >= 2  # fresh template + idempotent insert


@NEED_PS
def test_fr14466_generated_webconfig_idempotent(tmp_path: Path):
    site = tmp_path / "irc-ntsa"
    site.mkdir()
    r1 = _run_install(site)
    assert r1.returncode == 0, r1.stdout + r1.stderr
    cfg = site / "web.config"
    body1 = cfg.read_text(encoding="utf-8")
    for name in _EXISTING:
        assert body1.count(f'name="{name}"') == 1, name
    assert 'url="^bob/v1/report/ws$" ignoreCase="true"' in body1
    assert "http://127.0.0.1:7700/bob/v1/report/ws" in body1

    r2 = _run_install(site)
    assert r2.returncode == 0, r2.stdout + r2.stderr
    body2 = cfg.read_text(encoding="utf-8")
    assert body1 == body2


def test_fr14466_report_ws_rule_does_not_match_plain_report():
    text = SCRIPT.read_text(encoding="ascii")
    m = re.search(
        r'<rule name="BobReportWsWebhook"[^>]*>\s*<match url="([^"]+)"',
        text,
    )
    assert m, "BobReportWsWebhook match missing"
    pat = m.group(1)
    rx = re.compile(pat, re.IGNORECASE)
    assert rx.match("bob/v1/report/ws")
    assert not rx.match("bob/v1/report")
    assert not rx.match("bob/v1/report/ws/extra")
    assert not rx.match("bob/v1/digest")


@NEED_PS
def test_fr14466_inserts_into_existing_config_without_ws(tmp_path: Path):
    """Idempotent insert when an older web.config lacks BobReportWsWebhook."""
    site = tmp_path / "irc-ntsa-old"
    site.mkdir()
    old = """<?xml version="1.0" encoding="UTF-8"?>
<configuration>
  <system.webServer>
    <rewrite>
      <rules>
        <rule name="BobReportWebhook" stopProcessing="true">
          <match url="^bob/v1/report$" ignoreCase="true" />
          <action type="Rewrite" url="http://127.0.0.1:7700/bob/v1/report" />
        </rule>
        <rule name="BobDigestWebhook" stopProcessing="true">
          <match url="^bob/v1/digest$" ignoreCase="true" />
          <action type="Rewrite" url="http://127.0.0.1:7700/bob/v1/digest" />
        </rule>
        <rule name="BobGitWebhook" stopProcessing="true">
          <match url="^bob/v1/git$" ignoreCase="true" />
          <action type="Rewrite" url="http://127.0.0.1:7700/bob/v1/git" />
        </rule>
      </rules>
    </rewrite>
  </system.webServer>
</configuration>
"""
    (site / "web.config").write_text(old, encoding="utf-8")
    r = _run_install(site)
    assert r.returncode == 0, r.stdout + r.stderr
    body = (site / "web.config").read_text(encoding="utf-8")
    assert body.count('name="BobReportWsWebhook"') == 1
    assert 'url="^bob/v1/report/ws$"' in body