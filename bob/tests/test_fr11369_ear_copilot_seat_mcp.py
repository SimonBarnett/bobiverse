"""FR #11369: Copilot seats load skills from https://bob-mcp.ntsa.uk/mcp only."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import bob_copilot as bc
import ear_copilot_workers as ecw

MACHINE = "flamingo"
MCP_URL = "https://bob-mcp.ntsa.uk/mcp"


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


def _models_ok() -> tuple[str, str]:
    return ("Copilot-MRB", "")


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


def test_copilot_seat_start_config_single_remote_catalog():
    doc = ecw.copilot_seat_start_config_document()
    servers = doc.get("mcpServers")
    assert isinstance(servers, list)
    assert len(servers) == 1
    entry = servers[0]
    assert entry.get("name") == "skill-dag"
    assert entry.get("url") == MCP_URL
    assert "command" not in entry
    blob = json.dumps(doc)
    assert ".grok/skills" not in blob
    assert "Copy-BobProjectSkills" not in blob
    assert "list_catalog" not in blob  # no duplicated inline catalog


def test_write_start_config_for_numbered_seats(tmp_path: Path):
    install, _home = _install(tmp_path, 2)
    for nick in ("flamingo-copilot1", "flamingo-copilot2"):
        path = ecw.write_copilot_seat_start_config(install, nick)
        assert path is not None and path.is_file()
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data["mcpServers"][0]["url"] == MCP_URL
        assert path.parent == ecw.copilot_seat_home(install, nick)


def test_default_launch_writes_start_config_before_helo(tmp_path: Path):
    install, home = _install(tmp_path, 2)
    lines: list[str] = []

    sup = ecw.CopilotSupervisor(
        machine=MACHINE,
        install_root=install,
        home=home,
        sleep=lambda _s: None,
        models_fetcher=_models_ok,
        log=lines.append,
    )
    started = sup.tick()
    assert started == ["flamingo-copilot1", "flamingo-copilot2"]
    for nick in started:
        cfg = ecw.copilot_seat_home(install, nick) / ecw.COPILOT_SEAT_START_CONFIG
        assert cfg.is_file(), nick
        assert MCP_URL in cfg.read_text(encoding="utf-8")
    assert any("start-config" in ln for ln in lines)