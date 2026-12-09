"""FR #14171: frozen CLI for the Airc silent watchdog scheduled task."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from airc_silent_watchdog import load_config_from_env, tick


def resolve_console_home() -> Path:
    for key in ("AIRC_CONSOLE_HOME", "AIRC_HOME", "CONSOLE_HOME"):
        raw = (os.environ.get(key) or "").strip()
        if raw:
            return Path(raw)
    install = (os.environ.get("AIRC_INSTALL_ROOT") or "").strip()
    if install:
        cfg = Path(install) / "config" / "airc-install.json"
        if cfg.is_file():
            try:
                import json

                data = json.loads(cfg.read_text(encoding="utf-8"))
                ch = (data.get("console_home") or data.get("ConsoleHome") or "").strip()
                if ch:
                    return Path(ch)
            except Exception:
                pass
    ai = (os.environ.get("BOB_AI_ROOT") or "").strip()
    if ai:
        return Path(ai) / "airc" / "home"
    return Path(r"C:\ai\airc\home")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="airc-watchdog")
    p.add_argument("--tick", action="store_true", help="run one watchdog evaluation")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--home", default="", help="console home (default: env / install json)")
    p.add_argument("--install-root", default="", help="airc install root for log paths")
    args = p.parse_args(argv)
    if not args.tick:
        p.print_help()
        return 2
    home = Path(args.home) if args.home else resolve_console_home()
    install_root = Path(args.install_root) if args.install_root else None
    if install_root is None:
        ir = (os.environ.get("AIRC_INSTALL_ROOT") or "").strip()
        if ir:
            install_root = Path(ir)
    cfg = load_config_from_env()
    result = tick(
        home=home,
        install_root=install_root,
        cfg=cfg,
        dry_run=bool(args.dry_run),
    )
    print(
        "airc-watchdog: action={action} why={why} service={service}".format(
            **{k: result.get(k, "") for k in ("action", "why", "service")}
        )
    )
    if result.get("action") == "restart" and not result.get("ok", True):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())