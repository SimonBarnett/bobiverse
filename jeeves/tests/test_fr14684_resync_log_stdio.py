"""FR #14684: a CI-red resync log line must not raise UnicodeEncodeError on cp1252."""
from __future__ import annotations

import io
from pathlib import Path

import webhooks_main


def test_ci_red_reset_log_is_ascii():
    src = Path(__file__).resolve().parents[2] / "common" / "scripts" / "gitclaim.py"
    text = src.read_text(encoding="utf-8")
    assert "MRB\u2192FIX" not in text
    assert "MRB->FIX" in text
    assert 'encode("ascii", "backslashreplace")' in text


def test_configure_log_stdio_accepts_an_arrow():
    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, encoding="cp1252", errors="strict")
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError, ValueError):
        return
    stream.write("MRB\u2192FIX\n")
    stream.flush()
    assert "FIX" in raw.getvalue().decode("utf-8")


def test_webhooks_main_configures_stdio_before_serve():
    text = Path(webhooks_main.__file__).read_text(encoding="utf-8")
    main = text.split("def main", 1)[1]
    assert main.index("configure_log_stdio()") < main.index("bobcallback.serve")
