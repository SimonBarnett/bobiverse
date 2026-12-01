"""FR #11032: jobs-watcher warm step calls Get-BobWin32ProcessRows after BobBridge import."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PSD1 = ROOT / "tray" / "src" / "BobBridge.psd1"
PSM1 = ROOT / "tray" / "src" / "BobBridge.psm1"


def test_fr11032_get_bob_win32_process_rows_exported_from_bob_bridge():
    psd1 = PSD1.read_text(encoding="utf-8-sig")
    psm1 = PSM1.read_text(encoding="utf-8-sig")
    assert "'Get-BobWin32ProcessRows'" in psd1 or "Get-BobWin32ProcessRows" in psd1
    assert "Get-BobWin32ProcessRows" in psm1
    assert "Export-ModuleMember" in psm1
    export_block = psm1[psm1.index("Export-ModuleMember") : psm1.index(")", psm1.index("Export-ModuleMember")) + 1]
    assert "Get-BobWin32ProcessRows" in export_block