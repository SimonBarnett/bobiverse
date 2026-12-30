# MRB #14738: idempotent Install-BobWebhooks must emit BobAircWebhook once.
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


@NEED_PS
def test_mrb14738_idempotent_install_emits_single_bob_airc_rule(tmp_path: Path):
    site = tmp_path / "irc-ntsa"
    site.mkdir()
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
    r1 = subprocess.run(args, capture_output=True, text=True, timeout=120, check=False)
    assert r1.returncode == 0, r1.stdout + r1.stderr
    body = (site / "web.config").read_text(encoding="utf-8")
    assert body.count('name="BobAircWebhook"') == 1
    assert re.search(r'url="\^bob/v1/airc\(\.\*\)"', body, re.IGNORECASE)
    assert "http://127.0.0.1:7700/bob/v1/airc{R:1}" in body
    r2 = subprocess.run(args, capture_output=True, text=True, timeout=120, check=False)
    assert r2.returncode == 0
    body2 = (site / "web.config").read_text(encoding="utf-8")
    assert body2.count('name="BobAircWebhook"') == 1