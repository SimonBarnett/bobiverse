"""FR #12062: load_silent_process_watchdog reloads only when module mtime changes."""
from __future__ import annotations

import importlib
from pathlib import Path

import bob_worker as bw


def _reset_watchdog_cache() -> None:
    bw._SILENT_PROCESS_WATCHDOG = None
    bw._SILENT_PROCESS_WATCHDOG_MTIME = -1.0


def test_fr12062_watchdog_skips_reload_when_mtime_unchanged(monkeypatch):
    """FR #10487 quiet-time must survive repeated health ticks without sync."""
    _reset_watchdog_cache()
    reloads: list[object] = []

    def _track_reload(mod):
        reloads.append(mod)
        return mod

    monkeypatch.setattr(importlib, "reload", _track_reload)

    unchanged = 1700000000.0

    def _same_mtime(_self):
        class _Stat:
            st_mtime = unchanged

        return _Stat()

    monkeypatch.setattr(Path, "stat", _same_mtime)

    first = bw.load_silent_process_watchdog()
    second = bw.load_silent_process_watchdog()

    assert first is second
    assert len(reloads) == 1


def test_fr12062_watchdog_reloads_when_mtime_changes(monkeypatch):
    _reset_watchdog_cache()
    reloads: list[object] = []

    def _track_reload(mod):
        reloads.append(mod)
        return mod

    monkeypatch.setattr(importlib, "reload", _track_reload)

    mtimes = iter([1700000000.0, 1700001000.0])

    def _changing_mtime(_self):
        class _Stat:
            st_mtime = next(mtimes)

        return _Stat()

    monkeypatch.setattr(Path, "stat", _changing_mtime)

    bw.load_silent_process_watchdog()
    bw.load_silent_process_watchdog()

    assert len(reloads) == 2