"""FR #11306: Invoke-JeevesEarCommand deterministic ear relay + cmd-trace read."""
from __future__ import annotations

import subprocess
from pathlib import Path

from repo_layout import ROOT

SCRIPT = ROOT / "common" / "scripts" / "Invoke-JeevesEarCommand.ps1"


def _read() -> str:
    return SCRIPT.read_text(encoding="utf-8")


def test_fr11306_script_pins_required_surface():
    t = _read()
    assert "Add-BobiverseOutboxLine.ps1" in t
    assert "JEEVES_CMD_TRACE" in t
    assert "BOB_CHAIR_HOME" in t
    assert "--home" in t
    assert "Administrator" not in t
    assert r"C:\Users\Administrator" not in t
    assert "function Parse-JeevesCmdTraceLine" in t
    assert "function Get-JeevesEarOutboxPath" in t
    assert "Invoke-JeevesEarCommandSelfTest" in t


def test_fr11306_selftest_passes():
    r = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(SCRIPT),
            "-SelfTest",
        ],
        capture_output=True,
        text=True,
        timeout=60,
        cwd=str(ROOT),
    )
    assert r.returncode == 0, (r.stdout, r.stderr)
    assert "SELFTEST OK" in r.stdout


def test_fr11306_dry_run_writes_privmsg(tmp_path: Path):
    ear_home = tmp_path / "ear"
    ear_home.mkdir()
    outbox = ear_home / "outbox.txt"
    trace = tmp_path / "chair" / "cmd-trace.log"
    trace.parent.mkdir(parents=True)
    trace.write_text("", encoding="utf-8")
    r = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(SCRIPT),
            "-Command",
            "!help focus",
            "-EarOutbox",
            str(outbox),
            "-Trace",
            str(trace),
            "-DryRun",
        ],
        capture_output=True,
        text=True,
        timeout=60,
        cwd=str(ROOT),
    )
    assert r.returncode == 0, (r.stdout, r.stderr)
    assert "PRIVMSG" in r.stdout
    assert not outbox.exists() or outbox.read_text(encoding="utf-8") == ""


def test_fr11306_reads_new_trace_rows(tmp_path: Path):
    ear_home = tmp_path / "ear"
    ear_home.mkdir()
    outbox = ear_home / "outbox.txt"
    trace = tmp_path / "chair" / "cmd-trace.log"
    trace.parent.mkdir(parents=True)
    seed = (
        "2026-12-01 13:16:00\tbob-test\tstatus\tJeeves status: version=1\n"
    )
    trace.write_text(seed, encoding="utf-8")
    new_rows = (
        "2026-12-01 13:16:58\tbob-test\thelp\tsyntax: !focus [strict on|off]\n"
        "2026-12-01 13:16:58\tbob-test\thelp\twhat: priority-sort !list and assign-on-!bored (simon/ops)\n"
        "2026-12-01 13:16:58\tbob-test\thelp\twho: ear,ops,owner,simon\n"
        "2026-12-01 13:16:58\tbob-test\thelp\texample: !focus strict on\n"
        "2026-12-01 13:16:58\tbob-test\thelp\trelated: !list !assign\n"
    )

    ps = f"""
$job = Start-Job -ScriptBlock {{
  Start-Sleep -Milliseconds 400
  Add-Content -LiteralPath '{trace}' -Value @'
{new_rows.strip()}
'@ -Encoding UTF8
}}
& '{SCRIPT}' -Command '!help focus' -EarOutbox '{outbox}' -Trace '{trace}' -TimeoutSec 3 -PollMs 100
Receive-Job $job -Wait | Out-Null
Remove-Job $job -Force
"""
    r = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
        capture_output=True,
        text=True,
        timeout=60,
        cwd=str(ROOT),
    )
    assert r.returncode == 0, (r.stdout, r.stderr)
    assert "syntax:" in r.stdout
    assert "what:" in r.stdout
    assert "related:" in r.stdout
    assert outbox.is_file()
    assert "!help focus" in outbox.read_text(encoding="utf-8")