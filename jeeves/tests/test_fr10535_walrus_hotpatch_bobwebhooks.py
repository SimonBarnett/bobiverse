"""FR #10535: walrus jeeves.exe hotpatch stops BobWebhooks with ircJeeves."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "jeeves" / "scripts" / "Install-JeevesWalrusWinRm.ps1"


def test_fr10535_install_script_stops_both_services():
    text = SCRIPT.read_text(encoding="utf-8-sig")
    assert "FR #10535" in text or "#10535" in text
    assert text.count("sc.exe stop BobWebhooks") >= 2
    assert text.count("sc.exe stop ircJeeves") >= 2
    assert "BobWebhooks did not stop" in text
    assert text.count("sc.exe start BobWebhooks") >= 2
    assert text.count("sc.exe start ircJeeves") >= 2
    assert "'BobWebhooks', 'ircJeeves'" in text or '"BobWebhooks", "ircJeeves"' in text
    assert "WalrusJeevesExeHolderStopPs" in text
    assert "ROLLBACK.ps1" in text