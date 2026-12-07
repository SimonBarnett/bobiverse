"""FR #14040: airc MSI upgrade must not run FindAircInstallDir (NOT Installed is true for the new ProductCode).

Symptom: upgrading fleet C:\\ai\\airc (1.0.7 / 3.0.2530) with 4.0.1 laid files under the MSI drop folder
because FindAircInstallDir overwrote INSTALLDIR during MajorUpgrade. UpgradeCode already matches; skip the CA
when WIX_UPGRADE_DETECTED is set (after FindRelatedProducts, before CostFinalize).
"""
from __future__ import annotations

from pathlib import Path

from repo_layout import REPO

PACK = REPO / "common" / "scripts" / "Pack-BobiverseRelease.ps1"
FIND_JS = REPO / "common" / "packaging" / "FindAircInstallDir.js"


def _t(p: Path) -> str:
    return p.read_text(encoding="utf-8-sig")


def test_fr14040_pack_skips_find_airc_installdir_on_upgrade():
    t = _t(PACK)
    airc_exec = t.split("$installDirExecSeq = if ($Name -eq 'airc') {", 1)[1].split(
        "} else {", 1
    )[0]
    airc_ui = t.split("$installDirUiSeq = if ($Name -eq 'airc') {", 1)[1].split(
        "} else {", 1
    )[0]
    want = "NOT Installed AND NOT WIX_UPGRADE_DETECTED"
    assert want in airc_exec, airc_exec
    assert want in airc_ui, airc_ui
    assert "FR #14040" in t


def test_fr14040_find_airc_js_comment_upgrade_skips_ca():
    t = _t(FIND_JS)
    assert "WIX_UPGRADE_DETECTED" in t or "upgrade" in t.lower()
    assert "FR #14040" in t