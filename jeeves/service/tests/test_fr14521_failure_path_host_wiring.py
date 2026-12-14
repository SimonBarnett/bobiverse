"""FR #14521: FailurePath wired into command dispatch and host lifetime."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROGRAM = ROOT / "Jeeves.Host" / "Program.cs"
IRCLINK = ROOT / "Jeeves.Host" / "IrcLink.cs"
CHAIR_BOOT = ROOT / "Jeeves.Host" / "ChairBoot.cs"


def test_fr14521_whisper_command_throw_uses_failure_path():
    src = IRCLINK.read_text(encoding="utf-8")
    chunk = src.split("cmd.Execute(clocked", 1)[1].split("return wires", 1)[0]
    assert "FailurePath.CommandThrew(api" in chunk.replace("\r\n", "\n")
    assert "cmd-throw" not in chunk


def test_fr14521_chair_worker_application_stopping_service_stop():
    src = PROGRAM.read_text(encoding="utf-8")
    worker = src.split("class ChairWorker", 1)[1]
    assert "ApplicationStopping" in worker
    assert "FailurePath.ServiceStop" in worker
    assert "IrcLink.IrcAnnounceReady" in worker


def test_fr14521_run_once_reader_and_irc_faults_use_service_fault():
    src = IRCLINK.read_text(encoding="utf-8")
    assert "FailurePath.ServiceFault(api" in src
    assert '"reader"' in src or "'reader'" in src
    assert '"irc"' in src or "'irc'" in src


def test_fr14521_chair_service_does_not_bind_bobcallback_port():
    """FR #14559: :7700 is BobWebhooks / http-only jeeves.exe, not jeeves-service."""
    boot = CHAIR_BOOT.read_text(encoding="utf-8")
    assert "BindCallback" not in boot
    src = PROGRAM.read_text(encoding="utf-8")
    main = src.split("public static int Main", 1)[1].split("static int SelfCheck", 1)[0]
    assert "BindCallback" not in main


def test_fr14521_self_check_failure_still_exercises_helper():
    """Existing self-check path stays for deterministic fixture coverage."""
    src = PROGRAM.read_text(encoding="utf-8")
    assert 'case "failure":' in src
    assert "FailurePath.CommandThrew(failApi" in src