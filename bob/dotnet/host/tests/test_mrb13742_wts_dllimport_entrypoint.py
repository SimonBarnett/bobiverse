"""MRB #13742: WTS imports must not rely on default P/Invoke names (Wts* vs WTS*)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "BobEar.Host" / "SeatUserSession.cs"


def test_wts_dllimport_lines_pin_entrypoint_not_method_name():
    text = SRC.read_text(encoding="utf-8")
    lines = [ln.strip() for ln in text.splitlines() if "DllImport" in ln and "Wts" in ln]
    assert lines, "expected WTS-related DllImport lines"
    for ln in lines:
        assert "EntryPoint" in ln, f"missing EntryPoint pin: {ln}"
        assert 'EntryPoint = "WTS' in ln, f"expected WTS* export pin: {ln}"