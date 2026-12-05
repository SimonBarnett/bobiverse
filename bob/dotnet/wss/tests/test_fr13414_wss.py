"""FR #13414: one outbound WebSocket on port 443 per nick. No 6667 or 6697 dial."""
import subprocess
from pathlib import Path

HOST = Path(__file__).resolve().parents[2] / "BobEar.Host" / "BobEar.Host.csproj"


def test_transport_refuses_cleartext_and_direct_tls():
    subprocess.check_call(["dotnet", "build", str(HOST), "-c", "Release", "-v", "q"])
    proc = subprocess.run(
        ["dotnet", "run", "--project", str(HOST), "-c", "Release", "--no-build", "--", "--self-check", "TransportChecks"],
        capture_output=True,
        text=True,
        check=False,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "refuse Bob-redqueen irc://irc.example:6667/" in out
    assert "refuse Bob-redqueen ircs://irc.example:6697/" in out
    assert "refuse Bob-redqueen wss://irc.example:6697/" in out
    assert "ok Bob-redqueen wss://wsirc.ntsa.uk/" in out
    assert "tcp=no" in out
    assert "direct-tls=no" in out
    assert "count=2" in out
    assert "seat=closed" in out
    assert "ear=open" in out


def test_workflow_scopes_the_wss_check():
    workflow = Path(__file__).resolve().parents[4] / ".github" / "workflows" / "build-bob-ear-wss.yml"
    text = workflow.read_text(encoding="utf-8")
    assert "bob/dotnet/wss/tests" in text
    assert "commands/" not in text.split("pytest")[-1]
