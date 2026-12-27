"""Native Watch-AgentHealth launcher source.
The release ships this as Watch-AgentHealth.exe; the PowerShell file remains the
full, reviewable implementation and is passed through unchanged for compatibility.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path


def resolve_powershell() -> str | None:
    """Locate a PowerShell host for Watch-AgentHealth.ps1 (FR #14881)."""
    override = (os.environ.get("BOB_WATCH_AGENTHEALTH_POWERSHELL") or "").strip()
    if override:
        return override
    for name in ("powershell.exe", "powershell", "pwsh"):
        found = shutil.which(name)
        if found:
            return found
    if sys.platform == "win32":
        windir = os.environ.get("WINDIR", r"C:\Windows")
        candidate = Path(windir) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
        if candidate.is_file():
            return str(candidate)
    return None


def main() -> int:
    try:
        import crash_report

        crash_report.install("Watch-AgentHealth")
    except Exception:
        pass
    here = Path(__file__).resolve().parent
    script = here / "Watch-AgentHealth.ps1"
    if not script.exists():
        script = Path(os.environ.get("BOB_WATCH_AGENTHEALTH_PS1", str(script)))
    ps = resolve_powershell()
    if not ps:
        print(
            "Watch-AgentHealth: PowerShell not found (this launcher requires Windows PowerShell or pwsh)",
            file=sys.stderr,
        )
        return 127
    cmd = [ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), *sys.argv[1:]]
    return subprocess.call(cmd, cwd=str(here))


if __name__ == "__main__":
    raise SystemExit(main())