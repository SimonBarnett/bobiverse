"""FR #13421: cut ircBob over to the net8 binary and roll back to the previous path."""
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "Install-BobEarNetService.ps1"


def run(*args: str) -> str:
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-File", str(SCRIPT), *args],
        capture_output=True,
        text=True,
        check=False,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    return out


def test_script_has_no_service_wrapper_and_dry_run_plans_cutover():
    text = SCRIPT.read_text(encoding="utf-8")
    assert "nssm" not in text.lower()
    assert "ircBob" in text
    assert "bob-ear.exe" in text
    out = run("-Action", "Cutover", "-InstallRoot", "C:\\ai\\bob", "-CurrentBinPath", "C:\\ai\\bob\\bob-ear.exe.bak", "-DryRun")
    assert "binPath=" in out
    assert "bob-ear.exe" in out
    assert "C:\\ai\\bob\\bob-ear.exe.bak" in out
    assert "restart/60000" in out
    assert "ircBob-binpath.rollback" in out


def test_rollback_restores_the_previous_binary():
    out = run("-Action", "Rollback", "-InstallRoot", "C:\\ai\\bob", "-CurrentBinPath", "C:\\ai\\bob\\python-ear.exe", "-DryRun")
    assert "python-ear.exe" in out
    assert "binPath=" in out
    assert "bob-ear.exe" not in out.split("binPath=")[-1]
