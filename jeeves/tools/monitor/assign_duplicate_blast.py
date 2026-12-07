#!/usr/bin/env python3
"""FR #14047: detect repeated assign:sent for the same nick+job (duplicate blast)."""
from __future__ import annotations

import sys
from pathlib import Path

from _common import EXIT_FINDING, EXIT_OK, resolve_homes, run_check

ASSIGN_DUPLICATE_BLAST_FP = "assign_duplicate_blast"


def _load_dedupe():
    from _common import ensure_script_dir_on_path

    ensure_script_dir_on_path("assign_outbox_dedupe.py", "gitclaim.py")
    import assign_outbox_dedupe as mod  # noqa: WPS433

    return mod


def _read_log_tail(path: Path, *, max_lines: int = 400) -> str:
    if not path.is_file():
        return ""
    try:
        lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    except OSError:
        return ""
    return "\n".join(lines[-max_lines:])


def check(args):
    chair, _digest = resolve_homes(args)
    dedupe = _load_dedupe()
    blobs = [
        _read_log_tail(chair / "cmd-trace.log"),
        _read_log_tail(chair / "stdout.log"),
    ]
    text = "\n".join(b for b in blobs if b)
    dups = dedupe.scan_assign_sent_duplicates(text)
    findings = []
    if dups:
        for item in dups:
            findings.append(
                f"{ASSIGN_DUPLICATE_BLAST_FP}: job={item.get('job')} "
                f"count={item.get('count')} window_s={item.get('window_s')}"
            )
    ok = not findings
    payload = {
        "ok": ok,
        "duplicates": dups,
        "findings": findings,
    }
    if findings:
        payload["fingerprint"] = ASSIGN_DUPLICATE_BLAST_FP
        payload["fingerprints"] = [ASSIGN_DUPLICATE_BLAST_FP]
    return payload, EXIT_OK if ok else EXIT_FINDING


def main(argv=None) -> int:
    return run_check(
        "assign_duplicate_blast",
        "Duplicate assign:sent blast detector (FR #14047)",
        check,
        argv,
    )


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    raise SystemExit(main())