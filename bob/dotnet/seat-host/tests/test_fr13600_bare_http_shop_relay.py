"""FR #13600: SeatSession.Relay must not speak bare HTTP status codes into the shop."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

# Same anchoring as SeatWire.BareHttpShopPayload (FR #8049 tray parity).
_BARE_HTTP_SHOP = re.compile(
    r"^(?:provider-http-\d{3}|HTTP\s*\d{3}|\d{3})$",
    re.IGNORECASE,
)

HOST = Path(__file__).resolve().parents[2] / "BobEar.Host" / "BobEar.Host.csproj"
WIRE = HOST.parent / "SeatWire.cs"
SESSION = HOST.parent / "SeatSession.cs"


def test_fr13600_mrb_bare_http_shapes_match_tray_without_catching_shop_wire():
    """Hostile (MRB): only full-line FR #8049 status tokens; never ACK/DONE or embedded digits."""
    for token in ("408", "503", "provider-http-408", "HTTP 408", "http 502"):
        assert _BARE_HTTP_SHOP.match(token), token
    for line in (
        "ACK MRB SimonBarnett/bobiverse#13652",
        "DONE MRB SimonBarnett/bobiverse#1 https://github.com/SimonBarnett/bobiverse/pull/1",
        "GIVEUP MRB SimonBarnett/bobiverse#1 reason=timeout",
        "1234",
        "408 extra",
        "error 408",
        "PRIVMSG #redqueen :still working",
    ):
        assert not _BARE_HTTP_SHOP.match(line.strip()), line


def test_fr13600_seat_wire_rejects_bare_http_status_codes():
    wire = WIRE.read_text(encoding="utf-8")
    assert "IsBareHttpShopPayload" in wire
    assert "provider-http-" in wire
    session = SESSION.read_text(encoding="utf-8")
    assert "IsBareHttpShopPayload(payload)" in session
    assert "relay-skip bare-http" in session


def test_fr13600_wire_checks_self_check():
    subprocess.check_call(["dotnet", "build", str(HOST), "-c", "Release", "-v", "q"])
    proc = subprocess.run(
        ["dotnet", "run", "--project", str(HOST), "-c", "Release", "--no-build", "--", "--self-check", "WireChecks"],
        capture_output=True,
        text=True,
        check=False,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "bare408=yes" in out
    assert "provider408=yes" in out
    assert "http408=yes" in out
    assert "ack=no" in out
    assert "done=no" in out
    assert "relay-guard=yes" in out
    assert "relay-log=yes" in out
    assert "failure-skip=yes" in out