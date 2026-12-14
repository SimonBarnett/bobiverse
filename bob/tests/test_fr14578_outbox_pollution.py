"""FR #14578: refuse polluted seat outbox (thinking glued to job-wire / multiline prose)."""
from __future__ import annotations

from pathlib import Path

import bob_worker as bw
import pytest

import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "common" / "scripts"))
from outbox_io import (  # noqa: E402
    outbox_append_refuse_reason,
    outbox_send_refuse_reason,
)

DONE = "PRIVMSG #redqueen :DONE FR SimonBarnett/bobiverse#14578 https://github.com/o/r/pull/1"
ACK = "PRIVMSG #redqueen :ACK FR SimonBarnett/bobiverse#14578 title"


@pytest.mark.parametrize(
    "text,reason",
    [
        ("", "empty"),
        ("line one\nline two", "multiline"),
        ("PRIVMSG #x :before DONE FR o/r#1 url", "embedded job-wire"),
        ("PRIVMSG #x :\x07bell", "control-char"),
        ("Still thinking about the fix.", "non-wire bare line"),
    ],
)
def test_append_refuse_reason(text: str, reason: str | None):
    assert outbox_append_refuse_reason(text) == reason


@pytest.mark.parametrize(
    "line,reason",
    [
        (DONE, None),
        (ACK, None),
        ("PRIVMSG #redqueen :I'll finish now. DONE FR SimonBarnett/bobiverse#1 u", "embedded job-wire"),
        ("PRIVMSG #redqueen :still thinking about DONE FR later", "embedded job-wire"),
        ("reason=require_machine=walrus", None),
        ("duplicate of #99", None),
        ("NACK FR SimonBarnett/bobiverse#1", None),
        ("# Heading prose dump that should never ship to IRC on bare shop lines", "non-wire bare line"),
        ("Let me think through this step by step.", "non-wire bare line"),
        ("x" * 500, "overlong bare line"),
    ],
)
def test_send_refuse_reason(line: str, reason: str | None):
    assert outbox_send_refuse_reason(line) == reason


def test_drain_refuses_polluted_privmsg(tmp_path: Path):
    out = tmp_path / "outbox.txt"
    out.write_text(
        "\n".join(
            [
                DONE,
                "PRIVMSG #redqueen :prose then DONE FR SimonBarnett/bobiverse#1 https://x",
                "reason=ok short",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    logs: list[str] = []
    sent: list[str] = []

    class FakeIrc:
        shop = "#redqueen"

        def say(self, target, text):
            sent.append(text)
            return True

    n = bw.drain_outbox(out, FakeIrc(), logs.append)
    assert n == 2
    assert any("DONE FR" in s for s in sent)
    assert sent[-1] == "reason=ok short"
    refused = [m for m in logs if "refused embedded job-wire" in m]
    assert len(refused) == 1


def test_append_outbox_line_refuses_multiline(tmp_path: Path):
    path = tmp_path / "outbox.txt"
    bw.ensure_outbox(path)
    ok = bw.append_outbox_line(path, "PRIVMSG #redqueen :ACK FR o/r#1\nextra")
    assert ok is False
    assert path.read_text(encoding="utf-8") == ""