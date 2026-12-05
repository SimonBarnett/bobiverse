"""FR #13451: a live ircBob cutover runs only with OperatorRun, and only when elevated."""
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "Install-BobEarNetService.ps1"


def test_live_cutover_stays_refused_until_operator_run():
    text = SCRIPT.read_text(encoding="utf-8")
    assert "nssm" not in text.lower()
    assert "OperatorRun" in text
    assert "elevation required" in text
    assert "sc.exe delete" in text
    assert "sc.exe create" in text
    assert "reg.exe export" in text
    assert "ROLLBACK.ps1" in text
    live = text.split("function Invoke-LiveCutover", 1)[1].split("switch ($Action)", 1)[0]
    assert live.index("--probe") < live.index("sc.exe stop")
    assert "probe did not register" in live
    assert "Restore-ExportedService" in live
    restore = text.split("function Restore-ExportedService", 1)[1].split("function Invoke-LiveCutover", 1)[0]
    assert "sc.exe create" in restore
    assert "reg.exe import" in restore
    assert "RUNNING" in restore
    proc = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-File",
            str(SCRIPT),
            "-Action",
            "Cutover",
            "-InstallRoot",
            "C:\\ai\\bob\\ear-net\\4.0.0",
            "-CurrentBinPath",
            "C:\\ai\\bob\\previous-ear.exe",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode != 0, out
    assert "live SCM change refused" in out
