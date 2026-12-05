"""FR #13450: the service host opens outbound WSS on port 443 and joins."""
import subprocess
from pathlib import Path

HOST = Path(__file__).resolve().parents[2] / "BobEar.Host"
CSPROJ = HOST / "BobEar.Host.csproj"


def test_worker_dials_wss_and_redacts_secrets():
    program = (HOST / "Program.cs").read_text(encoding="utf-8")
    assert "ClientEarSocket" in program
    assert "wss://wsirc.ntsa.uk/" in program
    assert "Timeout.Infinite" not in program
    session = (HOST / "WssIrcSession.cs").read_text(encoding="utf-8")
    assert "ClientWebSocket" in session
    assert "6667" not in session
    assert "new TcpClient" not in session
    assert "SslStream" not in session
    subprocess.check_call(["dotnet", "build", str(CSPROJ), "-c", "Release", "-v", "q"])
    proc = subprocess.run(
        ["dotnet", "run", "--project", str(CSPROJ), "-c", "Release", "--no-build", "--", "--self-check", "HostChecks", "dial"],
        capture_output=True,
        text=True,
        check=False,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "dial=wss://wsirc.ntsa.uk/" in out
    assert "PASS <redacted>" in out
    assert "AUTHENTICATE <redacted>" in out
    assert "authenticate-plain=yes" in out
    assert "nick-after-sasl=yes" in out
    assert "NICK Bob-redqueen" in out
    assert "cap-end=yes" in out
    assert "join=3" in out
    assert "joined=yes" in out
    assert "secret-in-log=no" in out
    assert "pass-sent=yes" in out
    assert "sasl-sent=yes" in out
    assert "connect=wss://wsirc.ntsa.uk/" in out
    assert "crlf=yes" in out
    assert "post-join-timeout=no" in out
    assert "cmd-reply=yes" in out
    assert "ping-reply=yes" in out
    assert "reply-place=yes" in out
    assert "super-secret-value" not in out
