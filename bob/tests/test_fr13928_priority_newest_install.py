"""FR #13928: tray StartPriorityExe prefers newest tools PriorityAgent over vendor pin."""
import subprocess
from pathlib import Path

from repo_layout import REPO

TRAY = REPO / "bob" / "tray" / "dialogs" / "BobTray.cs"
COMMON = REPO / "bob" / "tray" / "dialogs" / "BobDialogsCommon.cs"
WATCH = REPO / "bob" / "tray" / "tools" / "Watch-BobTray.ps1"
RESOLVE = REPO / "bob" / "tray" / "src" / "Public" / "Resolve-BobTrayPriorityAgentExe.ps1"
PSD1 = REPO / "bob" / "tray" / "src" / "BobBridge.psd1"


def test_priority_start_resolves_newest_not_vendor_only():
    cs = TRAY.read_text(encoding="utf-8-sig")
    common = COMMON.read_text(encoding="utf-8-sig")
    ps = WATCH.read_text(encoding="utf-8-sig")
    assert "Common.ResolvePriorityAgentExe(root)" in cs
    assert "TryPriorityPrintNewestInstall" in common
    assert "--print-newest-install" in common
    assert "PRIORITY_AGENT_EXE" in common
    assert "Get-BobTrayPriorityAgentExePath" in ps
    assert "Resolve-BobTrayPriorityAgentExe -InstallRoot $RepoRoot" in ps
    assert RESOLVE.is_file()
    assert "Resolve-BobTrayPriorityAgentExe" in PSD1.read_text(encoding="utf-8")


def test_fr13928_priority_resolve_lives_in_common_not_bob_tray():
    cs = TRAY.read_text(encoding="utf-8-sig")
    assert "CollectPriorityAgentInstallCandidates" not in cs
    assert "TryPriorityPrintNewestInstall" not in cs


def test_resolver_honours_priority_agent_exe_override(tmp_path):
    install = tmp_path / "bob"
    vendor_dir = install / "vendor" / "priority"
    vendor_dir.mkdir(parents=True)
    vendor = vendor_dir / "PriorityAgent.exe"
    vendor.write_bytes(b"MZ-vendor")
    override = tmp_path / "newer.exe"
    override.write_bytes(b"MZ-newer")
    script = (
        RESOLVE.read_text(encoding="utf-8")
        + "\n"
        + f"$env:PRIORITY_AGENT_EXE = '{override}'\n"
        + f"Resolve-BobTrayPriorityAgentExe -InstallRoot '{install}'\n"
    )
    proc = subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command", script],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    assert str(override).lower() in proc.stdout.strip().lower()