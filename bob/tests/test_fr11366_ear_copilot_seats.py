"""FR #11366: ear starts <machine>-copilot1..N when allowance and !copilot target allow."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import bob_copilot as bc
import copilot_dispatch as cd
import ear_copilot_workers as ecw


@pytest.fixture(autouse=True)
def _isolate_copilot_supervisor_state():
    with ecw._CONNECTED_COPILOT_LOCK:
        ecw._CONNECTED_COPILOT.clear()
    with ecw._BUSY_COPILOT_LOCK:
        ecw._BUSY_COPILOT.clear()
    yield
    with ecw._CONNECTED_COPILOT_LOCK:
        ecw._CONNECTED_COPILOT.clear()
    with ecw._BUSY_COPILOT_LOCK:
        ecw._BUSY_COPILOT.clear()

MACHINE = "flamingo"
NOW = 1_700_000_000.0


def _models_ok() -> tuple[str, str]:
    return ("Copilot-MRB", "")


def _allowance_ok(home: Path) -> None:
    (home / "copilot-allowance.json").write_text(
        json.dumps(
            {
                "remaining": 10,
                "state": "ok",
                "unlimited": False,
                "fetched_at": "2026-12-01T00:00:00Z",
            }
        )
        + "\n",
        encoding="utf-8",
    )


def _install(tmp_path: Path, count: int) -> tuple[Path, Path]:
    install = tmp_path / "install"
    home = tmp_path / "home"
    install.mkdir(parents=True)
    home.mkdir(parents=True)
    bc.store_copilot_count(install, count, home=home)
    return install, home


def _supervisor(
    tmp_path: Path,
    *,
    count: int,
    allowance_file: bool = True,
    digest_allowance: bool | None = None,
) -> ecw.CopilotSupervisor:
    install, home = _install(tmp_path, count)
    if allowance_file:
        _allowance_ok(home)
    digest = None
    if digest_allowance is not None:
        digest = {"copilot": {"start_allowance": digest_allowance, "state": "ok"}}
    return ecw.CopilotSupervisor(
        machine=MACHINE,
        install_root=install,
        home=home,
        digest_doc=digest,
        sleep=lambda _s: None,
        models_fetcher=_models_ok,
    )


def test_target_two_spawns_copilot1_and_copilot2(tmp_path: Path):
    sup = _supervisor(tmp_path, count=2)
    started = sup.tick()
    assert started == ["flamingo-copilot1", "flamingo-copilot2"]
    assert sup.tick() == []
    assert sorted(ecw.connected_copilot_nicks(MACHINE)) == [
        "flamingo-copilot1",
        "flamingo-copilot2",
    ]


def test_off_target_starts_nothing(tmp_path: Path):
    sup = _supervisor(tmp_path, count=0)
    assert sup.tick() == []
    assert ecw.connected_copilot_nicks(MACHINE) == []


def test_exhausted_allowance_starts_nothing(tmp_path: Path):
    install, home = _install(tmp_path, 2)
    (home / "copilot-allowance.json").write_text(
        json.dumps({"remaining": 0, "state": "ok", "unlimited": False}) + "\n",
        encoding="utf-8",
    )
    assert not cd.has_allowance(home)
    sup = ecw.CopilotSupervisor(
        machine=MACHINE,
        install_root=install,
        home=home,
        sleep=lambda _s: None,
        models_fetcher=_models_ok,
    )
    assert sup.tick() == []


def test_digest_start_allowance_false_blocks_without_chair_file(tmp_path: Path):
    install, home = _install(tmp_path, 2)
    sup = ecw.CopilotSupervisor(
        machine=MACHINE,
        install_root=install,
        home=home,
        digest_doc={"copilot": {"start_allowance": False}},
        sleep=lambda _s: None,
        models_fetcher=_models_ok,
    )
    assert sup.tick() == []


def test_busy_seat_not_drained_when_target_drops(tmp_path: Path):
    install, home = _install(tmp_path, 2)
    _allowance_ok(home)
    sup = ecw.CopilotSupervisor(
        machine=MACHINE,
        install_root=install,
        home=home,
        sleep=lambda _s: None,
        models_fetcher=_models_ok,
    )
    sup.tick()
    ecw.note_copilot_connected("flamingo-copilot1", True)
    ecw.note_copilot_connected("flamingo-copilot2", True)
    ecw.note_copilot_busy("flamingo-copilot2", True)
    bc.store_copilot_count(install, 1, home=home)
    victims = ecw.pick_copilot_drain_victims(
        ["flamingo-copilot1", "flamingo-copilot2"], 1, MACHINE
    )
    assert victims == ["flamingo-copilot1"]
    assert not ecw.is_copilot_busy("flamingo-copilot1")


def test_raise_target_spawns_missing_only(tmp_path: Path):
    sup = _supervisor(tmp_path, count=1)
    sup.tick()
    bc.store_copilot_count(sup.install_root, 3, home=sup.home)
    started = sup.tick()
    assert started == ["flamingo-copilot2", "flamingo-copilot3"]