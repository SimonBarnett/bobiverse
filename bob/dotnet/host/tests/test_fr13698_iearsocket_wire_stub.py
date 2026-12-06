"""FR #13698: SeatUserChecks.WireSocket must implement IEarSocket.IsOpen (host build CS0535)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "BobEar.Host" / "Checks" / "SeatUserChecks.cs"


def test_wire_socket_declares_is_open():
    text = SRC.read_text(encoding="utf-8")
    start = text.index("sealed class WireSocket")
    end = text.index("\n    }", start)
    body = text[start:end]
    assert "IEarSocket" in body
    assert "IsOpen" in body