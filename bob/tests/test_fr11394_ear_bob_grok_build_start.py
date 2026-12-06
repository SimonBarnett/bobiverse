"""FR #11394: bob ear starts agent Bob on Grok Build CLI from GET /bob/v1/models."""
from __future__ import annotations

from pathlib import Path

import ear_cloud_workers as ecw


def _models_doc(cli: str = "Grok Build", model: str = "composer-2.5") -> dict:
    return {
        "agents": [
            {"agent": "Bob", "cli": cli, "model": model, "effort": "low"},
        ]
    }


def test_fr11394_resolve_bob_ear_start_reads_agent_and_cli(monkeypatch, tmp_path):
    monkeypatch.setattr(
        ecw,
        "weights_agent_row",
        lambda name, env=None: {
            "cli": "Grok Build",
            "model": "composer-2.5",
            "effort": "low",
        },
    )
    fake = tmp_path / "agent.exe"
    fake.write_bytes(b"stub")
    monkeypatch.setattr(ecw, "_resolve_grok_agent_exe", lambda env=None: fake)

    model, row, exe, err = ecw.resolve_bob_ear_start()
    assert err == ""
    assert model == "composer-2.5"
    assert exe == fake
    assert str(row.get("cli") or "") == "Grok Build"


def test_fr11394_missing_grok_build_cli_fails_start(monkeypatch):
    monkeypatch.setattr(
        ecw,
        "weights_agent_row",
        lambda name, env=None: {"cli": "Cursor", "model": "composer-2.5"},
    )
    monkeypatch.setattr(ecw, "_resolve_grok_agent_exe", lambda env=None: None)

    _model, _row, _exe, err = ecw.resolve_bob_ear_start()
    assert "Grok Build" in err
    assert "Cursor" in err


def test_fr11394_missing_grok_build_exe_fails_start(monkeypatch):
    monkeypatch.setattr(
        ecw,
        "weights_agent_row",
        lambda name, env=None: {"cli": "Grok Build", "model": "composer-2.5"},
    )
    monkeypatch.setattr(ecw, "_resolve_grok_agent_exe", lambda env=None: None)

    _model, _row, _exe, err = ecw.resolve_bob_ear_start()
    assert err == "Grok Build CLI is missing"


def test_fr11394_run_pair_logs_bob_grok_build_start(monkeypatch, tmp_path):
    fake = tmp_path / "grok-agent.exe"
    fake.write_bytes(b"stub")
    monkeypatch.setattr(
        ecw,
        "resolve_bob_ear_start",
        lambda env=None: ("composer-2.5", {"cli": "Grok Build"}, fake, ""),
    )
    monkeypatch.setattr(ecw, "cloud_nicks", lambda machine: ["box-cloud1"])
    monkeypatch.setattr(ecw, "read_build", lambda install_root: "test-build")
    monkeypatch.setattr(ecw, "cloud_seats_suppressed_detail", lambda *a, **k: ("", ""))

    import bob_seats as bs

    monkeypatch.setattr(bs, "cloud_target", lambda install_root: 2)
    monkeypatch.setattr(bs, "should_restart_cloud_seat", lambda *a, **k: False)

    lines: list[str] = []

    ecw.run_pair(
        host="example.test",
        port=6697,
        machine="box",
        shop="#box",
        install_root=tmp_path,
        log=lines.append,
    )
    joined = "\n".join(lines)
    assert "step=start" in joined
    assert "agent=Bob" in joined
    assert "cli=Grok Build" in joined
    assert "exe=" in joined
    assert str(fake) in joined
    assert "agent.cmd" not in joined


def test_fr11394_seat_session_pins_grok_build_start_log():
    src = (Path(__file__).resolve().parents[1] / "dotnet" / "BobEar.Host" / "SeatSession.cs").read_text(
        encoding="utf-8"
    )
    assert 'start agent=Bob cli=Grok Build exe=' in src
    assert "IsGrokBuildCli" in src


def test_fr11394_grok_build_cli_uses_agent_exe_even_for_composer(monkeypatch, tmp_path):
    """Composer model ids must not force Cursor agent.cmd when cli is Grok Build (FR #11394)."""
    fake = tmp_path / "agent.exe"
    fake.write_bytes(b"stub")
    monkeypatch.setattr(ecw, "_resolve_grok_agent_exe", lambda env=None: fake)
    rd = tmp_path / "run"
    rd.mkdir()
    launcher = rd / "launch-cursor.ps1"
    launcher.write_text(
        "\n".join(
            [
                "$ErrorActionPreference = 'Stop'",
                "$prompt = 'p'",
                "& 'C:\\cursor\\agent.cmd' --trust --workspace 'C:\\w' -- $prompt",
                "exit $LASTEXITCODE",
            ]
        ),
        encoding="utf-8",
    )
    row = {"cli": "Grok Build", "model": "composer-2.5", "effort": "low"}
    via = ecw._apply_bob_row_to_cursor_launcher(rd, str(tmp_path / "ws"), row)
    text = launcher.read_text(encoding="utf-8")
    assert via == "agent.exe"
    assert str(fake) in text
    assert "agent.cmd" not in text