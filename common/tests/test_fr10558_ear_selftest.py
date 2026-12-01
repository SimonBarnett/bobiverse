"""FR #10558: bob-ear --selftest covers frozen startup imports and prior_irc dry-run."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from repo_layout import ROOT

IRC = ROOT / "common" / "scripts" / "irc_agent.py"
BUILD = ROOT / "bob" / "scripts" / "Build-BobEar.ps1"
START = ROOT / "bob" / "scripts" / "Start-Bob.ps1"
INSTALL_ART = ROOT / "bob" / "scripts" / "Install-BobEarArtifact.ps1"


def test_fr10558_irc_agent_defines_selftest_entry():
    text = IRC.read_text(encoding="utf-8")
    assert "FR #10558" in text
    assert "run_ear_selftest" in text
    assert '"--selftest"' in text or "'--selftest'" in text
    assert "selftest ok" in text


def test_fr10558_run_ear_selftest_prints_ok(capsys):
    sys.path.insert(0, str(ROOT / "common" / "scripts"))
    import importlib

    ear = importlib.import_module("irc_agent")
    importlib.reload(ear)
    ear.run_ear_selftest()
    out = capsys.readouterr().out
    assert "selftest ok" in out


def test_fr10558_build_bob_ear_pins_selftest_and_prior_irc():
    t = BUILD.read_text(encoding="utf-8-sig")
    assert "FR #10558" in t
    assert "prior_irc" in t
    assert "--selftest" in t


def test_fr10558_start_bob_pins_launch_backoff():
    t = START.read_text(encoding="utf-8-sig")
    assert "FR #10558" in t
    assert "ear-launch-state.json" in t
    assert "BOB_EAR_SHORT_EXIT_S" in t


def test_fr10558_install_bob_ear_artifact_script_exists():
    assert INSTALL_ART.is_file()
    t = INSTALL_ART.read_text(encoding="utf-8-sig")
    assert "FR #10558" in t
    assert "build-bob-ear.yml" in t
    assert "rate_limit" in t.lower() or "RateLimit" in t
    assert "no-ear-run-for-commit" in t or "no_run_for_commit" in t