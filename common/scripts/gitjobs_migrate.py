#!/usr/bin/env python3
"""Walrus gitjobs schema migrate helpers (FR #10993).

Dry-run is CI-safe: validates migration SQL on disk without opening MSSQL.
Live apply is operator/walrus-only via sqlcmd / Invoke-Sqlcmd (see connection doc).
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

GITJOBS_SCHEMA_VERSION = 13

_SECRET_MARKERS = re.compile(
    r"(?i)(password\s*=|pwd\s*=|connectionstring\s*=.*(?:pwd|password)|-----BEGIN)"
)

_REQUIRED_FRAGMENTS = (
    "CREATE SCHEMA [gitjobs]",
    "gitjobs.SchemaVersion",
    "gitjobs.Job",
    "UX_gitjobs_Job_BucketRepoTaskIssue",
    "CK_gitjobs_Job_Bucket",
)


def _repo_root(start: Path | None = None) -> Path:
    here = (start or Path(__file__)).resolve().parent
    for p in (here, *here.parents):
        if (p / "common" / "scripts" / "repo_layout.py").is_file():
            return p
    raise FileNotFoundError("bobiverse repo root not found from gitjobs_migrate.py")


def migration_dir(repo: Path | None = None) -> Path:
    return (_repo_root(repo) if repo is None else repo) / "jeeves" / "sql" / "gitjobs"


def migration_files(repo: Path | None = None) -> list[Path]:
    root = migration_dir(repo)
    if not root.is_dir():
        return []
    return sorted(root.glob("*.sql"))


_GO_RE = re.compile(r"^\s*GO\s*;?\s*$", re.IGNORECASE)


def split_tsql_batches(text: str) -> list[str]:
    """Split a script on T-SQL ``GO`` batch terminators (line-only)."""
    batches: list[str] = []
    chunk: list[str] = []
    for line in text.splitlines():
        if _GO_RE.match(line):
            body = "\n".join(chunk).strip()
            if body:
                batches.append(body)
            chunk = []
        else:
            chunk.append(line)
    body = "\n".join(chunk).strip()
    if body:
        batches.append(body)
    return batches


def validate_migration_sql(text: str) -> list[str]:
    """Return human-readable validation errors (empty list = ok).

    ``001_schema.sql`` must create the schema and name every job bucket.
    Later files are incremental alters and only have to be non-empty SQL
    with no credential markers.
    """
    errs: list[str] = []
    if not text.strip():
        return ["migration SQL is empty"]
    if _SECRET_MARKERS.search(text):
        errs.append("migration SQL must not contain credential markers")
    low = text.lower()
    creates_schema = "create schema" in low
    if not creates_schema:
        if "go" not in low and not low.strip().endswith(";"):
            errs.append("incremental migration needs a statement")
        return errs
    for frag in _REQUIRED_FRAGMENTS:
        key = frag.lower()
        if key not in low and key.replace("[", "").replace("]", "") not in low:
            errs.append(f"missing required fragment: {frag}")
    batches = split_tsql_batches(text)
    if len(batches) < 3:
        errs.append(f"expected multiple GO batches, got {len(batches)}")
    for bucket in ("unaccepted", "accepted", "done"):
        if bucket not in low:
            errs.append(f"bucket check must mention {bucket!r}")
    return errs


def dry_run_migrate(repo: Path | None = None) -> dict:
    """Validate all ``*.sql`` migrations under jeeves/sql/gitjobs."""
    files = migration_files(repo)
    if not files:
        return {
            "ok": False,
            "schema_version": GITJOBS_SCHEMA_VERSION,
            "files": [],
            "batches": 0,
            "errors": ["no migration SQL files found"],
        }
    errors: list[str] = []
    total_batches = 0
    rel_paths: list[str] = []
    for path in files:
        text = path.read_text(encoding="utf-8")
        rel_paths.append(str(path.name))
        file_errs = validate_migration_sql(text)
        if file_errs:
            errors.extend(f"{path.name}: {e}" for e in file_errs)
        total_batches += len(split_tsql_batches(text))
    return {
        "ok": not errors,
        "schema_version": GITJOBS_SCHEMA_VERSION,
        "files": rel_paths,
        "batches": total_batches,
        "errors": errors,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="gitjobs schema migrate (dry-run default)")
    p.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="validate SQL on disk only (default)",
    )
    p.add_argument(
        "--repo",
        type=Path,
        default=None,
        help="bobiverse repo root (default: auto)",
    )
    args = p.parse_args(argv)
    if not args.dry_run:
        print(
            "ERROR live MSSQL apply is not supported here; use sqlcmd per jeeves/docs/gitjobs-connection.md",
            file=sys.stderr,
        )
        return 2
    result = dry_run_migrate(args.repo)
    if result["ok"]:
        print(
            f"OK gitjobs migrate dry-run schema_version={result['schema_version']} "
            f"files={result['files']} batches={result['batches']}"
        )
        return 0
    for err in result["errors"]:
        print(f"ERROR {err}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())