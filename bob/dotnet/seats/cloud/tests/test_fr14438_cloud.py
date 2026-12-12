"""FR #14438: cloud MEF outbox writer builds and writes monitoring/DONE/NACK."""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DRIVER = ROOT / "tests" / "Driver" / "BobEar.Cloud.Driver.csproj"
PROJECT = ROOT / "BobEar.Seat.Cloud.csproj"


def run(mode: str, outbox: Path | None = None) -> str:
    cmd = ["dotnet", "run", "--project", str(DRIVER), "-c", "Release", "-v", "q", "--", mode]
    if outbox is not None:
        cmd.append(str(outbox))
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    return out


def test_cloud_seat_project_builds_without_host():
    text = PROJECT.read_text(encoding="utf-8")
    assert "BobEar.Host" not in text
    subprocess.check_call(["dotnet", "build", str(PROJECT), "-c", "Release", "-v", "q"])


def test_monitoring_redacts_and_skips_heartbeat(tmp_path: Path):
    box = tmp_path / "outbox.txt"
    out = run("monitor", box)
    assert "lines=3" in out
    assert "redacted=yes" in out
    assert "cloud=yes" in out
    text = box.read_text(encoding="utf-8")
    assert "cloud: status RUNNING" in text
    assert "cloud: hello" in text
    assert "cloud: tool shell started" in text
    assert "sekret" not in text


def test_done_and_nack_terminal_wire(tmp_path: Path):
    done_box = tmp_path / "done.txt"
    done = run("done", done_box)
    assert "DONE FR SimonBarnett/bobiverse#14438" in done
    assert "dup=suppressed" in done
    nack = run("nack", tmp_path / "nack.txt")
    assert "NACK FR SimonBarnett/bobiverse#14438 reason=cloud_failed" in nack


def test_seat_wire_matches_job_terminal_exact():
    host = Path(__file__).resolve().parents[3] / "BobEar.Host" / "SeatWire.cs"
    src = host.read_text(encoding="utf-8")
    assert "MatchesJobTerminal" in src
    assert "NACK" in src.split("JobTerminal")[1]