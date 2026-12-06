"""MRB #13645: SeatUserChecks wire stub must not copy Windows ComSpec on Linux CI."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "BobEar.Host" / "Checks" / "SeatUserChecks.cs"


def test_wire_stub_uses_os_windows_guard_before_comspec_copy():
    text = SRC.read_text(encoding="utf-8")
    assert "WriteStubAgent" in text
    assert "OperatingSystem.IsWindows()" in text
    idx = text.index("WriteStubAgent")
    chunk = text[idx : text.index("sealed class WireSocket", idx)]
    assert "File.Copy" in chunk
    assert chunk.index("OperatingSystem.IsWindows()") < chunk.index("File.Copy")