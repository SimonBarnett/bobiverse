"""FR #12597: Roslyn VBCSCompiler server must survive silent watchdog on flamingo."""
from __future__ import annotations

import sys
from pathlib import Path

from repo_layout import REPO

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / "common" / "scripts"
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))

import gitclaim  # noqa: E402
import silent_process_watchdog as spw  # noqa: E402

REAPER = REPO / "bob" / "tray" / "dialogs" / "SilentProcessReaper.cs"

# Intake cmdline from SimonBarnett/bobiverse#12597 (pid 29344).
FLAMINGO_VBCS_12597 = (
    '"C:\\Program Files\\dotnet\\dotnet.exe" exec '
    '"C:\\Program Files\\dotnet\\sdk\\8.0.427\\Roslyn\\bincore\\VBCSCompiler.dll" '
    '"-pipename:OyU6QnGkISUvOryCjWnMgkQn0ZrvgYe4dLAEI7S8cI8"'
)


def test_fr12597_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(
            title="reap: silent 29344 (flamingo)",
            labels=("via-intake",),
        )
        == "silent_reap_receipt"
    )


def test_fr12597_vbcs_compiler_server_exempt_matches_intake_cmdline():
    assert spw.roslyn_vbcs_compiler_server_exempt(FLAMINGO_VBCS_12597, "dotnet.exe") is True
    assert spw.roslyn_vbcs_compiler_server_exempt("vbcscompiler.exe", "VBCSCompiler.exe") is True
    assert spw.roslyn_vbcs_compiler_server_exempt("dotnet.exe build foo.csproj", "dotnet.exe") is False


def test_fr12597_vbcs_compiler_server_not_reaped_when_idle():
    clock = [0.0]
    proc = spw.ProcessRow(pid=29344, name="dotnet.exe", cmdline=FLAMINGO_VBCS_12597)
    kills: list[int] = []

    wd = spw.SilentProcessWatchdog(
        spare_pids=set(),
        list_procs=lambda: [proc],
        read_activity=lambda _: spw.ActivityFingerprint(0, 0),
        log_size=lambda *_: None,
        kill_tree=lambda pid: kills.append(pid) or True,
        file_intake=lambda *_: None,
        clock=lambda: clock[0],
    )
    wd.tick(force=True)
    clock[0] += 500.0
    wd.tick(force=True)
    assert kills == []


def test_fr12597_wedged_dotnet_build_still_reaped():
    clock = [1000.0]
    proc = spw.ProcessRow(pid=9001, name="dotnet.exe", cmdline="dotnet.exe build tray.csproj")

    kills: list[int] = []

    wd = spw.SilentProcessWatchdog(
        spare_pids=set(),
        list_procs=lambda: [proc],
        read_activity=lambda _: spw.ActivityFingerprint(1, 1),
        log_size=lambda *_: None,
        kill_tree=lambda pid: kills.append(pid) or True,
        file_intake=lambda *_: None,
        clock=lambda: clock[0],
    )
    wd.tick(force=True)
    clock[0] += 181.0
    wd.tick(force=True)
    assert kills == [9001]


def test_fr12597_tray_reaper_parity():
    t = REAPER.read_text(encoding="utf-8")
    assert "RoslynVbcsCompilerServerExempt" in t
    assert "vbcscompiler.dll" in t
    assert "FR #12597" in t


def test_fr12597_reap_silent_close_comment_cites_exempt():
    import reap_silent_receipt as rsr

    assert "FR #12597" in rsr.CLOSE_COMMENT
    assert "VBCSCompiler" in rsr.CLOSE_COMMENT