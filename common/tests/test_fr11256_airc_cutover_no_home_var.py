"""FR #11256: Get-BobiverseAircServiceNetIrcArgsFromInterim must not assign ``$home``.

Windows PowerShell 5.1 treats automatic ``$HOME`` as read-only; a local ``$home``
assignment throws before the flamingo cutover helper can build IRC args.
"""
from __future__ import annotations

import os
import re
import subprocess
import textwrap
from pathlib import Path

import pytest

from repo_layout import ROOT

COMMON = ROOT / "common" / "scripts" / "Bobiverse-Common.ps1"
FN = "Get-BobiverseAircServiceNetIrcArgsFromInterim"


def _function_body() -> str:
    text = COMMON.read_text(encoding="utf-8")
    start = text.index(f"function {FN}")
    next_fn = text.index("function ", start + len("function "))
    return text[start:next_fn]


def test_fr11256_interim_irc_helper_no_home_assignment():
    body = _function_body()
    assert "11256" in body or "11057" in body
    assert not re.search(r"(?im)^\s*\$home\s*=", body), (
        f"read-only $HOME clash: local $home assignment in {FN}"
    )
    assert "$consoleHome" in body


@pytest.mark.skipif(os.name != "nt", reason="PowerShell helper")
def test_fr11256_interim_irc_helper_runs_under_winps():
    script = textwrap.dedent(
        f"""
        $ErrorActionPreference = 'Stop'
        . '{COMMON}'
        $params = '--home "C:\\\\ai\\\\airc" --machine flamingo --password-file "C:\\\\ai\\\\airc\\\\home\\\\ergo.password" --sasl'
        $out = Get-BobiverseAircServiceNetIrcArgsFromInterim -AppParameters $params
        if ($out -notmatch '--home') {{ throw "missing --home in: $out" }}
        Write-Output 'ok'
        """
    )
    proc = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            script,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "ok" in proc.stdout