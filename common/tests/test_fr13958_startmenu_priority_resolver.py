"""FR #13958: Start Menu Priority shortcut uses Resolve-BobTrayPriorityAgentExe (same as tray)."""
from __future__ import annotations

import subprocess
from pathlib import Path

from repo_layout import REPO

COMMON = REPO / "common" / "scripts" / "Bobiverse-Common.ps1"
RESOLVE = REPO / "bob" / "tray" / "src" / "Public" / "Resolve-BobTrayPriorityAgentExe.ps1"


def test_startmenu_priority_uses_shared_tray_resolver():
    text = COMMON.read_text(encoding="utf-8")
    anchor = text.find("# CI: common/tests/test_agent_startmenu_links.py")
    assert anchor >= 0
    chunk = text[anchor : anchor + 1800]
    assert "Resolve-BobiverseShortcutPriorityAgentExe" in chunk
    assert "$priExe = Resolve-BobiverseShortcutPriorityAgentExe" in chunk
    assert "D:\\tools\\PriorityAgent" not in chunk
    assert "$priTools" not in chunk


def test_shortcut_priority_helper_dotsources_tray_resolver():
    text = COMMON.read_text(encoding="utf-8")
    assert "function Resolve-BobiverseShortcutPriorityAgentExe" in text
    assert "Resolve-BobTrayPriorityAgentExe.ps1" in text
    assert "Resolve-BobTrayPriorityAgentExe -InstallRoot" in text
    assert RESOLVE.is_file()


def test_get_bobiverse_shortcut_spec_priority_honours_env_override(tmp_path: Path) -> None:
    install = tmp_path / "bob"
    tray_pub = install / "tray" / "src" / "Public"
    tray_pub.mkdir(parents=True)
    (install / "vendor" / "priority").mkdir(parents=True)
    vendor = install / "vendor" / "priority" / "PriorityAgent.exe"
    vendor.write_bytes(b"MZ-vendor")
    (tray_pub / "Resolve-BobTrayPriorityAgentExe.ps1").write_text(
        RESOLVE.read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    override = tmp_path / "override.exe"
    override.write_bytes(b"MZ-override")
    script = tmp_path / "run-shortcut-spec.ps1"
    script.write_text(
        COMMON.read_text(encoding="utf-8")
        + "\n"
        + f"$env:PRIORITY_AGENT_EXE = '{override}'\n"
        + f"$spec = Get-BobiverseShortcutSpec -Product bob -InstallRoot '{install}' "
        + "-IncludeTray -Icon 'C:\\x\\bob-systray.ico' -MachineId m\n"
        + "$pri = $spec | Where-Object { $_.Name -eq 'Priority' } | Select-Object -First 1\n"
        + "if (-not $pri) { throw 'Priority spec missing' }\n"
        + "Write-Output $pri.Target\n",
        encoding="utf-8",
    )
    proc = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(script),
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 0, proc.stderr
    assert str(override).lower() in proc.stdout.strip().lower()