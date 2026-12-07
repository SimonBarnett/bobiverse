"""FIX #13742: ubuntu host CI gates for seat user-error wire and drain wait."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOST = ROOT / "BobEar.Host"


def test_launch_honors_bob_ear_seat_user_error_before_workspace() -> None:
    src = (HOST / "SeatSession.cs").read_text(encoding="utf-8")
    launch = src[src.index("string Launch(") : src.index("readonly record struct Launched")]
    no_agent = launch.index('BOB_EAR_SEAT_NO_AGENT") == "1"')
    user_err = launch.index('BOB_EAR_SEAT_USER_ERROR")')
    workspace = launch.index("SeatWire.Workspace")
    assert no_agent < user_err < workspace


def test_loop_skips_grok_probe_when_user_error_fixture_set() -> None:
    src = (HOST / "SeatSession.cs").read_text(encoding="utf-8")
    assert "BOB_EAR_SEAT_USER_ERROR" in src
    assert "skipAgentProbe" in src
    assert 'Environment.GetEnvironmentVariable("BOB_EAR_SEAT_HOLD") == "1"' in src


def test_drain_wait_pins_agent_exe_fixture() -> None:
    src = (HOST / "Checks" / "HostChecks.cs").read_text(encoding="utf-8")
    drain = src[src.index("static int DrainWait()") : src.index("sealed class OpenSocket")]
    assert "BOB_EAR_SEAT_AGENT_EXE" in drain
    assert "TimeSpan.FromSeconds(15)" in drain