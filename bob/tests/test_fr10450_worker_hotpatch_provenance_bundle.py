"""FR #10450: worker hotpatch must swap exe, sha256, and provenance together."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
INSTALL = ROOT / "bob" / "scripts" / "Install-BobWorkerHotpatch.ps1"
FLEET = ROOT / "common" / "scripts" / "Update-BobFleet.ps1"


def test_fr10450_install_script_requires_provenance_bundle():
    text = INSTALL.read_text(encoding="utf-8")
    assert "FR #10450" in text
    assert "bob-worker.exe.sha256" in text
    assert "provenance.txt" in text
    assert "ROLLBACK.ps1" in text
    assert "_hotpatch_" in text and "worker-" in text
    assert "artifact missing provenance.txt" in text


def test_fr10450_updatefleet_backs_up_and_copies_provenance():
    text = FLEET.read_text(encoding="utf-8")
    assert "FR #10450" in text
    assert text.count("provenance.txt missing after") >= 1
    idx = text.find("Install-UpdateFleetWorkerRemote")
    remote = text[idx:]
    assert "provenance.txt" in remote
    assert "bob-worker.exe.sha256" in remote