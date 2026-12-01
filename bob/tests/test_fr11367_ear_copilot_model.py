"""FR #11367: Copilot seats start only when /models lists the catalog model id."""
from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest

import bob_copilot as bc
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


def _models_doc(*ids: str) -> dict:
    return {
        "agents": [],
        "clis": {
            "Copilot": {
                "models": {i: {"contexts": {}} for i in ids},
            }
        },
    }


def _install(tmp_path: Path, count: int) -> tuple[Path, Path]:
    install = tmp_path / "install"
    home = tmp_path / "home"
    install.mkdir(parents=True)
    home.mkdir(parents=True)
    bc.store_copilot_count(install, count, home=home)
    (home / "copilot-allowance.json").write_text(
        json.dumps({"remaining": 10, "state": "ok", "unlimited": False}) + "\n",
        encoding="utf-8",
    )
    return install, home


def _supervisor(
    tmp_path: Path,
    *,
    fetcher,
    count: int = 2,
    lines: list[str] | None = None,
) -> ecw.CopilotSupervisor:
    install, home = _install(tmp_path, count)
    out: list[str] = lines if lines is not None else []

    def _launch(**kwargs):
        log = kwargs.get("log") or (lambda _l: None)
        nick = str(kwargs.get("nick") or "")
        model = str(kwargs.get("model") or "")

        def _run() -> None:
            ecw.note_copilot_connected(nick, True)
            log(ecw.log_line("HELO", nick, model=model))

        th = threading.Thread(target=_run, daemon=True)
        th.start()
        return th

    return ecw.CopilotSupervisor(
        machine=MACHINE,
        install_root=install,
        home=home,
        sleep=lambda _s: None,
        models_fetcher=fetcher,
        launch_seat=_launch,
        log=out.append,
    )


def test_helo_model_equals_copilot_mrb_catalog_id(tmp_path: Path):
    lines: list[str] = []

    def fetcher() -> tuple[str, str]:
        return ecw.resolve_copilot_seat_catalog_model(_models_doc("Copilot-MRB"))

    sup = _supervisor(tmp_path, fetcher=fetcher, lines=lines)
    started = sup.tick()
    assert started == ["flamingo-copilot1", "flamingo-copilot2"]
    assert any("model=Copilot-MRB" in ln for ln in lines)


def test_missing_catalog_id_refuses_and_names_copilot_mrb(tmp_path: Path):
    lines: list[str] = []

    def fetcher() -> tuple[str, str]:
        return ecw.resolve_copilot_seat_catalog_model(_models_doc())

    sup = _supervisor(tmp_path, fetcher=fetcher, lines=lines)
    assert sup.tick() == []
    assert ecw.connected_copilot_nicks(MACHINE) == []
    assert any("refuse" in ln and "missing Copilot-MRB" in ln for ln in lines)


def test_malformed_document_refuses_without_substitute(tmp_path: Path):
    lines: list[str] = []

    def fetcher() -> tuple[str, str]:
        return ecw.resolve_copilot_seat_catalog_model(None)

    sup = _supervisor(tmp_path, fetcher=fetcher, lines=lines)
    assert sup.tick() == []
    assert any("models_unavailable" in ln for ln in lines)


def test_fresh_models_lookup_each_spawn(tmp_path: Path):
    state = {"n": 0}

    def fetcher() -> tuple[str, str]:
        state["n"] += 1
        if state["n"] == 1:
            return ("Copilot-MRB", "")
        return ("", "missing Copilot-MRB")

    sup = _supervisor(tmp_path, fetcher=fetcher, count=1)
    assert sup.tick() == ["flamingo-copilot1"]
    bc.store_copilot_count(sup.install_root, 2, home=sup.home)
    assert sup.tick() == []
    assert state["n"] == 2


def test_copilot_catalog_id_when_mrb_absent(tmp_path: Path):
    """FR #11392 forward: prefer ``Copilot-MRB``; else single ``Copilot`` clis id."""
    lines: list[str] = []

    def fetcher() -> tuple[str, str]:
        return ecw.resolve_copilot_seat_catalog_model(_models_doc("Copilot"))

    sup = _supervisor(tmp_path, fetcher=fetcher, count=1, lines=lines)
    sup.tick()
    assert any("model=Copilot" in ln for ln in lines)
    assert not any("model=Copilot-MRB" in ln for ln in lines)