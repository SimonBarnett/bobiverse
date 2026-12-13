"""FR #13413: native service host, no NSSM, ear behaviours, auth.json DACL left alone."""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOST = ROOT / "BobEar.Host" / "BobEar.Host.csproj"


def run(*args: str) -> str:
    subprocess.check_call(["dotnet", "build", str(HOST), "-c", "Release", "-v", "q"])
    proc = subprocess.run(
        ["dotnet", "run", "--project", str(HOST), "-c", "Release", "--no-build", "--", "--self-check", *args],
        capture_output=True,
        text=True,
        check=False,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    return out


def test_host_is_windows_service_without_nssm():
    text = (ROOT / "BobEar.Host" / "BobEar.Host.csproj").read_text(encoding="utf-8")
    assert "Microsoft.Extensions.Hosting.WindowsServices" in text
    assert "commands/" not in text.replace("\\", "/")
    assert "seats/" not in text.replace("\\", "/")
    out = run("HostChecks", "service")
    assert "service=ircBob" in out
    assert "windows-service=yes" in out
    assert "scm-direct=yes" in out
    assert "wrapper=no" in out
    blob = "\n".join(p.read_text(encoding="utf-8") for p in (ROOT / "BobEar.Host").rglob("*.cs"))
    assert "nssm" not in blob.lower()


def test_nick_channels_outbox_and_side_effects():
    out = run("HostChecks", "channels", "RedQueen")
    assert "Bob-redqueen" in out
    assert "#bobiverse,#wonderland,#redqueen" in out
    box = run("HostChecks", "outbox")
    assert "sent=1" in box
    assert "dropped=1" in box
    assert "held=yes" in box
    assert "hello=yes" in box
    assert "airc-replies=yes" in box
    transcript = run("HostChecks", "transcript")
    assert "2026-12-05T14:00:00Z #redqueen simon hello there" in transcript
    assert "airc=yes" in transcript
    assert "airc-stray=no" in transcript
    shake = run("HostChecks", "handshake")
    assert "accept" in shake
    assert "refuse" in shake
    shop = run("HostChecks", "shopop")
    assert "shop=yes" in shop
    assert "other=no" in shop
    assert "kick-other=no" in shop
    ping = run("HostChecks", "ping")
    assert ping.splitlines()[0] == "pong"
    assert ping.splitlines()[1] == "none"
    assert ping.splitlines()[2] == "pong"
    assert ping.splitlines()[3] == "none"


def test_auth_json_dacl_unchanged_and_stores_split():
    auth = run("HostChecks", "auth")
    assert "read=yes" in auth
    assert "dacl=same" in auth
    assert "setacl=no" in auth
    assert "icacls=no" in auth
    digest_src = (ROOT / "BobEar.Host" / "SeatDigest.cs").read_text(encoding="utf-8")
    assert "SetAccessControl" not in digest_src
    guard_src = (ROOT / "BobEar.Host" / "AuthJsonGuard.cs").read_text(encoding="utf-8")
    assert "SetAccessControl" not in guard_src
    store = run("HostChecks", "store")
    assert "cursor=0" in store
    assert "copilot=1" in store
    assert "marker=yes" in store
    assert "last=2" in store
