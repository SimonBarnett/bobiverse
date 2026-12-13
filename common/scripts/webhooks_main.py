#!/usr/bin/env python3
"""webhooks.exe entry. API and git webhooks. Not the IRC chair.

Service BobWebhooks runs this executable. ircJeeves runs jeeves.exe.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import bobcallback
import jeeves_settings



def configure_log_stdio() -> None:
    """FR #14684: cp1252 stdout raises on a non-ASCII log line and drops the resync HTTP response."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            continue


def main() -> None:
    configure_log_stdio()
    p = argparse.ArgumentParser(description="Bob webhooks and API listener")
    p.add_argument("--digest-home", default="", help="Digest home (queue, hours, jira files)")
    p.add_argument("--chair-home", default="", help="Chair home for appliance-settings.json")
    p.add_argument("--bind", default="127.0.0.1")
    p.add_argument("--port", type=int, default=7700)
    args = p.parse_args()
    digest = Path(args.digest_home).expanduser() if args.digest_home else bobcallback.bobreport.digest_path(Path(".")).parent
    if args.chair_home:
        applied = jeeves_settings.apply_file_settings(Path(args.chair_home).expanduser())
        print("INFO webhooks settings_applied=" + ",".join(applied), flush=True)
    bobcallback.assert_home_usable(digest)
    import webhook_resync

    webhook_resync.start_hourly(digest)
    import intake_poll
    import digest_ws

    print(f"INFO digest_ws path={digest_ws.PATH}", flush=True)
    intake_poll.start(digest)
    try:
        httpd = bobcallback.serve(digest, host=args.bind, port=args.port)
    except OSError as exc:
        print(f"ERROR webhooks bind failed host={args.bind} port={args.port} err={exc}", flush=True)
        raise SystemExit(1) from exc
    host, port = httpd.server_address[:2]
    print(f"INFO webhooks listen {host}:{port} exe=webhooks", flush=True)
    bobcallback.serve_forever_guarded(httpd)


if __name__ == "__main__":
    main()
