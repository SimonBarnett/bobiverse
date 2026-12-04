# -*- coding: utf-8 -*-
"""Hourly GitHub FR/MRB resync for BobWebhooks. The chair does not run this."""
from __future__ import annotations

import threading
import time
from pathlib import Path

_LOCK = threading.Lock()


def run_once(home: Path, *, force: bool = False, log=None) -> dict:
    """One authenticated resync. A second caller while one is running gets note=busy."""
    _log = log or (lambda _s: None)
    if not _LOCK.acquire(blocking=False):
        return {"ok": True, "note": "busy", "added": 0, "repos": []}
    try:
        import chair_health
        import focus_ignore

        token, source = chair_health.default_token()
        _log(f"INFO webhooks-resync token source: {source} (value never logged)")
        if not token:
            return {"ok": False, "error": "no token"}
        return chair_health.resync_cycle(
            Path(home),
            token=token,
            ignored=list(focus_ignore.ignored_list(Path(home))),
            force_refresh=bool(force),
            essential=bool(force),
            log=_log,
        )
    finally:
        _LOCK.release()


def start_hourly(home: Path, *, interval_s: float | None = None) -> None:
    """Daemon thread: one resync now, then every hour. Not the IRC chair."""
    import chair_health

    every = float(chair_health.RESYNC_S if interval_s is None else interval_s)

    def _loop() -> None:
        while True:
            try:
                out = run_once(Path(home), force=False, log=lambda s: print(s, flush=True))
                print(
                    "INFO webhooks-resync "
                    f"ok={out.get('ok')} note={out.get('note') or ''} "
                    f"added={out.get('added', 0)}",
                    flush=True,
                )
            except Exception as exc:  # noqa: BLE001
                print(f"WARN webhooks-resync error: {type(exc).__name__}: {exc}", flush=True)
            time.sleep(every)

    threading.Thread(target=_loop, name="webhooks-resync", daemon=True).start()
