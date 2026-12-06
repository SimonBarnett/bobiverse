"""MRB #13666: hostile pin — Jeeves click gates on JeevesJDrivePresent, not raw Directory.Exists."""
from repo_layout import REPO

TRAY = REPO / "bob" / "tray" / "dialogs" / "BobTray.cs"


def _click_body(cs: str) -> str:
    start = cs.find("miJeeves.Click += delegate {")
    assert start >= 0
    end = cs.find("miAgents.DropDownItems.Add(miJeeves)", start)
    assert end > start
    return cs[start:end]


def test_jeeves_menu_click_checks_jdrive_present_before_start():
    cs = TRAY.read_text(encoding="utf-8-sig")
    click = _click_body(cs)
    assert 'JeevesJDrivePresent(@"J:\\")' in click
    gate = click.find("J: map missing")
    start = click.find("StartJeevesExe()")
    assert 0 <= gate < start


def test_jeeves_jdrive_present_delegates_to_helper():
    cs = TRAY.read_text(encoding="utf-8-sig")
    i = cs.find("bool JeevesJDrivePresent(string driveRoot)")
    assert i >= 0
    body = cs[i : i + 400]
    assert "JeevesJDrive.Present(driveRoot)" in body
    assert "Directory.Exists" not in body