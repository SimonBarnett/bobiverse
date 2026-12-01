"""FR #5188 / #5189: airc defaults to TLS 993; 6697 remains override + fallback."""
from __future__ import annotations

import argparse
import errno
import socket
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import airc_console_service as svc  # noqa: E402


def test_resolve_irc_ports_default_then_6697():
    assert svc.resolve_irc_ports(993) == [993, 6697]


def test_resolve_irc_ports_explicit_6697_then_993():
    assert svc.resolve_irc_ports(6697) == [6697, 993]


def test_resolve_irc_ports_custom_then_both_tls():
    assert svc.resolve_irc_ports(7000) == [7000, 993, 6697]


def test_argparse_default_port_is_993(monkeypatch):
    monkeypatch.delenv("AIRC_IRC_PORT", raising=False)
    args = svc.build_arg_parser().parse_args([])
    assert args.port == 993


def test_argparse_env_override_6697(monkeypatch):
    monkeypatch.setenv("AIRC_IRC_PORT", "6697")
    args = svc.build_arg_parser().parse_args([])
    assert args.port == 6697


def test_start_scripts_default_993():
    roots = Path(__file__).resolve().parents[1] / "scripts"
    for name in (
        "Start-AircConsole.ps1",
        "Start-AircConsole-Fleet.ps1",
        "Start-AircConsoleSideBySide.ps1",
    ):
        text = (roots / name).read_text(encoding="utf-8")
        assert "[int]$Port = 993" in text, name
        assert "[int]$Port = 6697" not in text, name


def test_resolve_irc_ports_still_orders_tls_listener_ports():
    """Port helpers remain for legacy scripts; Airc service dials WSS only (FR #11445)."""
    assert svc.resolve_irc_ports(993) == [993, 6697]
