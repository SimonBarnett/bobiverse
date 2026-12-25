"""FR #14852: truncated WriteAllText + site=is must not open intake (disk full)."""

from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import runtime_failure  # noqa: E402

MANGLED_MSG = "Exception calling WriteAllText with 2 argument(s): There"


def test_fr14852_should_skip_truncated_writealltext_there():
    assert runtime_failure.should_skip_runtime_report(
        RuntimeError(MANGLED_MSG), message=MANGLED_MSG
    )


def test_fr14852_should_skip_site_is_writealltext():
    assert runtime_failure.should_skip_runtime_report(
        RuntimeError(MANGLED_MSG),
        message=MANGLED_MSG,
        site="is",
    )


def test_fr14852_report_mangled_message_no_intake(monkeypatch, tmp_path):
    posts: list[tuple[str, str]] = []

    def fake_post(title, body, **kw):
        posts.append((title, body))
        return {"ok": True}

    monkeypatch.setenv("BOB_RUNTIME_FAILURE_DIR", str(tmp_path / "rf"))
    runtime_failure._SEEN.clear()
    r = runtime_failure.report(
        "tray",
        RuntimeError(MANGLED_MSG),
        site="is",
        filer_post=fake_post,
    )
    assert r.get("skipped") == "disk_full"
    assert posts == []