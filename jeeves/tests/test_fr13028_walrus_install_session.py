"""FR #13028: walrus install uses the current logon when CredMan has no target."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "jeeves" / "scripts" / "Install-JeevesWalrusWinRm.ps1"


def test_fr13028_missing_credman_uses_current_user():
    text = SCRIPT.read_text(encoding="utf-8")
    assert "return $null" in text
    assert "cred_auth" in text
    assert "current_user" in text
    assert "-Credential $cred" in text
    assert "New-PSSession -ComputerName $ComputerName -SessionOption $sessOpt" in text


def test_fr13028_stale_build_lock_does_not_refuse():
    text = SCRIPT.read_text(encoding="utf-8")
    assert "7200" in text
    assert "build_locks_stale" in text
    assert "build-locks.json shows active builds; refuse restart" in text
