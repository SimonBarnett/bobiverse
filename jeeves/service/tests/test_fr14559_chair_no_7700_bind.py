"""FR #14559: net8 jeeves-service must not register 127.0.0.1:7700 (BobWebhooks owns it)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROGRAM = ROOT / "Jeeves.Host" / "Program.cs"
CHAIR_BOOT = ROOT / "Jeeves.Host" / "ChairBoot.cs"
INSTALL_NET = ROOT / "install" / "Install-JeevesNetService.ps1"
INSTALL_CHAIR = ROOT.parent / "scripts" / "Install-Jeeves.ps1"


def test_fr14559_main_does_not_bind_callback_port():
    src = PROGRAM.read_text(encoding="utf-8")
    main = src.split("public static int Main", 1)[1].split("static int SelfCheck", 1)[0]
    assert "BindCallback" not in main
    assert ":7700" not in main and "7700" not in main


def test_fr14559_chair_boot_has_no_http_listener_bind():
    boot = CHAIR_BOOT.read_text(encoding="utf-8")
    assert "HttpListener" not in boot
    assert "BindCallback" not in boot
    assert "7700" not in boot


def test_fr14559_chair_worker_does_not_surface_callback_bind_fault():
    src = PROGRAM.read_text(encoding="utf-8")
    worker = src.split("class ChairWorker", 1)[1]
    assert "CallbackBindError" not in worker


def test_fr14559_install_docs_split_7700_ownership():
    text = INSTALL_CHAIR.read_text(encoding="utf-8")
    assert "BobWebhooks owns 127.0.0.1:7700" in text or "BobWebhooks owns :7700" in text
    assert "ircJeeves is --chair-only" in text or "chair-only" in text.lower()
    net = INSTALL_NET.read_text(encoding="utf-8")
    assert "7700" not in net