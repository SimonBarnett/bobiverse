"""FR #13664: elevated tray remaps J: from HKCU\\Network when missing in the high token."""
from __future__ import annotations

import re
import uuid
from pathlib import Path

from repo_layout import REPO

TRAY = REPO / "bob" / "tray" / "dialogs" / "BobTray.cs"
WATCH = REPO / "bob" / "tray" / "tools" / "Watch-BobTray.ps1"
HELPER = REPO / "bob" / "tray" / "dialogs" / "JeevesJDrive.cs"
BUILD = REPO / "bob" / "scripts" / "Build-BobDialogs.ps1"


def test_jeeves_j_drive_helper_remaps_from_registry_without_logging_remote():
    src = HELPER.read_text(encoding="utf-8-sig")
    assert "WNetAddConnection2" in src
    assert "Network" in src and "RemotePath" in src
    assert "ParseDriveLetter" in src
    assert "JeevesJDrive.Present" in TRAY.read_text(encoding="utf-8-sig")
    assert "JeevesJDrive.cs" in BUILD.read_text(encoding="utf-8-sig")
    assert not re.search(r"TrayLifecycle\.Write\([^)]*remote", src, re.I)
    watch = WATCH.read_text(encoding="utf-8-sig")
    ps_fn = watch[watch.find("function Test-BobTrayJeevesDrive") : watch.find("function Start-BobTrayPriorityExe")]
    for line in ps_fn.splitlines():
        if "Write-TrayLog" in line:
            assert "remote" not in line.lower()
            assert "RemotePath" not in line


def test_powershell_jeeves_drive_remaps_drive_letter_only():
    watch = WATCH.read_text(encoding="utf-8-sig")
    start = watch.find("function Test-BobTrayJeevesDrive {")
    end = watch.find("function Start-BobTrayPriorityExe {", start)
    fn = watch[start:end]
    assert "HKCU:\\Network" in fn
    assert "net.exe use" in fn
    assert "-match '^([A-Za-z]):" in fn


def test_non_drive_letter_fixture_stays_plain_exists(tmp_path: Path):
    """FR #13664: directory fixtures are not HKCU-remapped (same as FR #8686)."""
    import subprocess

    watch = WATCH.read_text(encoding="utf-8-sig")
    start = watch.find("function Test-BobTrayJeevesDrive {")
    end = watch.find("function Start-BobTrayPriorityExe {", start)
    fn = watch[start:end]
    missing = tmp_path / ("no-j-" + uuid.uuid4().hex)
    mapped = tmp_path / "mapped-j"
    mapped.mkdir()
    script = fn + "\n" + (
        "if (Test-BobTrayJeevesDrive -DriveRoot '%s') { 'MISSING_PRESENT' } else { 'MISSING_QUIT' }\n"
        "if (Test-BobTrayJeevesDrive -DriveRoot '%s') { 'MAPPED_OK' } else { 'MAPPED_QUIT' }\n"
    ) % (str(missing), str(mapped))
    proc = subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command", script],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    out = proc.stdout
    assert "MISSING_QUIT" in out
    assert "MAPPED_OK" in out
    assert "MISSING_PRESENT" not in out


def test_parse_drive_letter_accepts_only_letter_colon():
    src = HELPER.read_text(encoding="utf-8-sig")
    tray = TRAY.read_text(encoding="utf-8-sig")
    assert "internal static char ParseDriveLetter" in src
    assert 'JeevesJDrivePresent(@"J:\\")' in tray