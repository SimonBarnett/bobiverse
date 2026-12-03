"""FR #13028: walrus WinRM install falls back when CredMan target is missing."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "jeeves" / "scripts" / "Install-JeevesWalrusWinRm.ps1"


def test_fr13028_connect_uses_credman_optional_and_existing_session():
    text = SCRIPT.read_text(encoding="utf-8-sig")
    assert "FR #13028" in text or "#13028" in text
    assert "Connect-JeevesWalrusWinRmSession" in text
    assert "-Optional" in text
    assert "existing_session" in text
    assert "current_user" in text
    assert "Get-PSSession" in text
    assert "owns_session" in text
    assert "cred_source" in text


def test_fr13028_live_path_uses_connect_helper_not_credman_throw():
    text = SCRIPT.read_text(encoding="utf-8-sig")
    assert "Connect-JeevesWalrusWinRmSession -ComputerName $ComputerName" in text
    idx_live = text.find("# Live path")
    idx_connect = text.find("Connect-JeevesWalrusWinRmSession", idx_live)
    idx_throw_cred = text.find(
        "Get-JeevesWalrusPSCredential -Target $CredTarget -DefaultUser $User", idx_live
    )
    assert idx_connect >= 0
    assert idx_throw_cred < 0, "live path must not require CredMan-only credential"


def test_install_script_stays_bomless_ascii():
    raw = SCRIPT.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    raw.decode("ascii")