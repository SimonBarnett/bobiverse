"""FR #10558: Install-BobEarArtifact.ps1 pins and verification gates."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

ART = ROOT / "bob" / "scripts" / "Install-BobEarArtifact.ps1"
EAR_DOC = ROOT / "bob" / "docs" / "bob-ear.md"


def test_fr10558_artifact_installer_pins():
    t = ART.read_text(encoding="utf-8-sig")
    assert "FR #10558" in t
    assert "no-ear-run-for-commit" in t
    assert "verify-failed" in t
    assert "rate-limited" in t.lower() or "RateLimit" in t
    assert "FR #12567" in t
    assert "CiRunRecordPath" in t
    assert "Install-BobEarExe.ps1" in t
    assert "Invoke-BobiverseBypassFileScript" in t
    assert "-SkipSmoke" not in t


def test_fr10558_bob_ear_doc_artifact_route():
    doc = EAR_DOC.read_text(encoding="utf-8")
    assert "FR #10558" in doc
    assert "Install-BobEarArtifact.ps1" in doc
    assert "ear-launch-state.json" in doc