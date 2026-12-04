"""FR #11363: bob ear owns shop ``!copilot ON|OFF|<n>`` (store max; spawn is FR-B)."""
from __future__ import annotations

import json
from pathlib import Path

import bob_copilot as bc
import focus_ignore as fi
import startworker as sw


def _decide(
    tmp_path: Path,
    *,
    body: str,
    channel: str = "#flamingo",
    write: bool = True,
    home: Path | None = None,
):
    install = tmp_path / "install"
    install.mkdir(parents=True, exist_ok=True)
    hm = home if home is not None else tmp_path / "home"
    hm.mkdir(parents=True, exist_ok=True)
    return bc.decide(
        body=body,
        nick="simon",
        account="simon",
        channel=channel,
        local_machine="flamingo",
        install_root=install,
        machine_of_nick=lambda _n: None,
        chair_nicks=("jeeves",),
        home=hm,
        write=write,
    ), install, hm


def test_parse_on_off_n():
    assert bc.parse("!copilot ON") == "on"
    assert bc.parse("!copilot off") == 0
    assert bc.parse("!copilot 4") == 4
    assert bc.parse("!copilot 0") == 0
    assert bc.parse("!copilot") == "status"
    assert bc.parse("!copilot MAYBE") == "usage"
    assert bc.parse("!seats 2") is None


def test_bare_status_default_on_one(tmp_path: Path):
    d, install, home = _decide(tmp_path, body="!copilot")
    assert d is not None and d.ok and d.reason == "status"
    assert d.line.startswith("copilot pool ")
    assert not (install / "config" / "copilot_target").is_file()


def test_off_then_bare_off_zero(tmp_path: Path):
    d1, install, home = _decide(tmp_path, body="!copilot off")
    assert d1 is not None and d1.ok and d1.target == 0
    assert (install / "config" / "copilot_target").read_text(encoding="utf-8").strip() == "0"
    d2, _, _ = _decide(tmp_path, body="!copilot", home=home, write=False)
    assert d2 is not None and d2.line.startswith("copilot pool ") and "seats 0/0" in d2.line
    assert fi.copilot_handoff_allowed(home) is False


def test_on_after_off_uses_default_one(tmp_path: Path):
    _decide(tmp_path, body="!copilot off")
    d, install, home = _decide(tmp_path, body="!copilot on")
    assert d is not None and d.ok and d.target == 1
    assert fi.copilot_handoff_allowed(home) is True
    assert (install / "config" / "copilot_target").read_text(encoding="utf-8").strip() == "1"


def test_n_persists_and_status(tmp_path: Path):
    d, install, home = _decide(tmp_path, body="!copilot 3")
    assert d is not None and d.ok and d.target == 3
    assert d.line == "ACK seats copilot max 3"
    d2, _, _ = _decide(tmp_path, body="!copilot", home=home, write=False)
    assert d2 is not None and "seats 0/3" in d2.line


def test_on_keeps_stored_count_above_zero(tmp_path: Path):
    _decide(tmp_path, body="!copilot 5")
    _decide(tmp_path, body="!copilot off")
    d, _, home = _decide(tmp_path, body="!copilot on")
    assert d is not None and d.target == 5
    assert fi.copilot_handoff_allowed(home) is True


def test_wrong_channel_silent(tmp_path: Path):
    d, install, home = _decide(tmp_path, body="!copilot on", channel="#bobiverse")
    assert d is not None and d.silent
    assert not (install / "config" / "copilot_target").is_file()


def test_usage_nack(tmp_path: Path):
    d, install, _ = _decide(tmp_path, body="!copilot MAYBE")
    assert d is not None and not d.ok and "was !copilot" in d.line
    assert not (install / "config" / "copilot_target").is_file()


def test_jeeves_dispatch_ignores_copilot(tmp_path: Path):
    assert fi.dispatch(tmp_path, "simon", "simon", "!copilot", ops=True) is None
    assert fi.dispatch(tmp_path, "simon", "simon", "!copilot off", ops=True) is None
    assert not fi.is_focus_family("!copilot")
    assert not fi.is_focus_family("!copilot on")