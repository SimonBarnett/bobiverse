"""FR #12091: Start-Bob silent reap on flamingo (pid 47548) — pre-sync ForceNew must not depend on sync allowed."""
from __future__ import annotations

import re
import sys
from pathlib import Path

from repo_layout import REPO

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / "common" / "scripts"
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))

import gitclaim  # noqa: E402
import silent_process_watchdog as spw  # noqa: E402

START = REPO / "bob" / "scripts" / "Start-Bob.ps1"
LIFE = REPO / "bob" / "tray" / "tools" / "BobTrayLifecycle.ps1"

# Intake cmdline from SimonBarnett/bobiverse#12091 (pid 47548).
FLAMINGO_START_BOB_12091 = (
    '"powershell.exe" -NoProfile -ExecutionPolicy Bypass -File '
    r"C:\ai\bob\.\scripts\Start-Bob.ps1 -MachineId flamingo "
    r"-InstallRoot C:\ai\bob\. -IrcHost irc.ntsa.uk"
)


def test_fr12091_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(title="reap: silent 47548 (flamingo)", labels=())
        == "silent_reap_receipt"
    )


def test_fr12091_issue_cmdline_is_service_launcher_exempt():
    assert spw.bobiverse_service_launch_exempt(FLAMINGO_START_BOB_12091) is True


def _extract_presync_tray_reload_fn(start_ps1: str) -> str:
    needle = "function Invoke-BobStartPreSyncSilentWatchdogTrayReload"
    chunk = start_ps1[start_ps1.index(needle) :]
    depth = 0
    started = False
    out: list[str] = []
    for line in chunk.splitlines(keepends=True):
        out.append(line)
        for ch in line:
            if ch == "{":
                depth += 1
                started = True
            elif ch == "}":
                depth -= 1
                if started and depth == 0:
                    return "".join(out)
    raise AssertionError("Invoke-BobStartPreSyncSilentWatchdogTrayReload brace mismatch")


def test_fr12091_start_bob_presync_tray_reload_before_no_update_branch():
    t = START.read_text(encoding="utf-8")
    idx_invoke = t.index("Invoke-BobStartPreSyncSilentWatchdogTrayReload -InstallRoot $InstallRoot")
    idx_no_update = t.index("$noUpdateReason = Get-BobiverseNoUpdateReason")
    assert idx_invoke < idx_no_update
    block = _extract_presync_tray_reload_fn(t)
    assert "Invoke-BobTraySilentWatchdogForceNewIfStale" in block
    assert re.search(r"FR #\d+ pre-sync", block)
    assert "no-update" in block.lower()


def test_fr12161_presync_fn_includes_forcenew_after_receipt_comments():
    """FR #12161: fixed 1200-char slice missed ForceNew when receipt comments grew."""
    block = _extract_presync_tray_reload_fn(START.read_text(encoding="utf-8"))
    assert "Invoke-BobTraySilentWatchdogForceNewIfStale" in block
    assert "LogTag" in block


def test_mrb13795_presync_test_uses_brace_extract_not_char_slice():
    """MRB #13795: regressed if presync block reverts to fixed-byte window (FR #6674 class)."""
    src = Path(__file__).read_text(encoding="utf-8")
    assert "_extract_presync_tray_reload_fn" in src
    fn = src.index("def test_fr12091_start_bob_presync_tray_reload_before_no_update_branch")
    nxt = src.index("\ndef ", fn + 1)
    body = src[fn:nxt]
    assert "_extract_presync_tray_reload_fn(t)" in body
    assert "fn_start + 1200" not in body


def test_fr12091_lifecycle_binary_behind_source_forces_tray_reload():
    t = LIFE.read_text(encoding="utf-8")
    fn = "function Invoke-BobTraySilentWatchdogForceNewIfStale"
    start = t.index(fn)
    end = t.index("function Test-BobTrayProcessPresent", start)
    block = t[start:end]
    assert "reaperBehindBinary" in block
    assert "SilentProcessReaper.cs" in block
    assert "bob-tray.exe" in block