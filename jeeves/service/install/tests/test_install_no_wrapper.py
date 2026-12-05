from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "Install-JeevesNetService.ps1"


def test_install_script_has_no_wrapper_and_pins_host():
    text = SCRIPT.read_text(encoding="utf-8").lower()
    assert "nssm" not in text
    assert "new-service" in text
    assert "--mode service" in text
    assert "jeeves_chair_host" in text
    assert "exit 4" in text
