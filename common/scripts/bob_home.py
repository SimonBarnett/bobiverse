r"""Bobiverse home layout + one-time migration from the pre-0.1.15 ``~\.agentic-irc-*`` homes.

Homes (no agentic_irc dependency):
  chair home   BOB_HOME           default ``~/.jeeves``      (Jeeves identity, operators, accounts)
  digest home  BOB_DIGEST_HOME    default ``~/.bobiverse``   (digest.json, registered-machines.json ...)
  config dir   BOB_CONFIG_DIR     default ``<install>/config`` (optional github.token, chair oper.cred)

``migrate_legacy`` COPIES the old home into the new one (never overwrites, never deletes) and
drops a marker, so the old home stays as a backup and the migration runs once. Secret values
are never printed; only file names and counts are reported.

FR #2350: auto-migrate only into canonical home basenames (``.bobiverse``, ``.jeeves``,
``home``, …). An explicit scratch ``--home`` (UAT under ``%TEMP%``) stays isolated unless
``BOB_MIGRATE_LEGACY=1`` or the caller passes ``old_homes=``.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path

MARKER = ".migrated-from-legacy.json"
CHAIR_NAME = ".jeeves"
DIGEST_NAME = ".bobiverse"
LEGACY_CHAIR_NAME = ".agentic-irc-jeeves"
LEGACY_DIGEST_NAME = ".agentic-irc-bobiverse"
# FR #2350: only these basenames auto-pull ~/.agentic-irc-* (scratch --home stays isolated).
# Opt-in: BOB_MIGRATE_LEGACY=1. Opt-out: BOB_HOME_NO_MIGRATE=1.
CANONICAL_HOME_NAMES = frozenset(
    {
        CHAIR_NAME.lower(),
        DIGEST_NAME.lower(),
        "home",
        "home-jeeves",
        "home-bob",
    }
)
# never carried over: live state of the old process
SKIP_SUFFIXES = (".log", ".pid", ".lock", ".tmp", ".pos")
SKIP_NAMES = {".agentic-irc-service-start", ".bobiverse-service-start", "agent.quit.request", MARKER}
SECRET_NAMES = ("report.secret", "github.token", "nickserv.password", "identity.json")
# the files the fleet cares about most (reported by name in the migration summary)
KEY_FILES = ("digest.json", "focus.json", "ignored.json", "queue.json", "registered-machines.json")
# FR #69: digest-only files must never land in the chair home (stale second roster -> webhook 400)
DIGEST_ONLY_FILES = frozenset(KEY_FILES)
# outbox basenames that need a companion cursor after migrate (FR #68)
OUTBOX_BASENAMES = ("chair-outbox.txt", "outbox.txt")


def _env_truthy(name: str) -> bool:
    return (os.environ.get(name) or "").strip().lower() in ("1", "true", "yes", "on")


def home_allows_legacy_migrate(new_home: Path) -> bool:
    """FR #2350: scratch / explicit UAT homes must not merge profile legacy agentic-irc trees.

    Returns False when ``BOB_HOME_NO_MIGRATE`` is set. Returns True when ``BOB_MIGRATE_LEGACY``
    is set, or when the home basename is a known fleet/chair/digest name (``.bobiverse``,
    ``.jeeves``, ``home``, …). Callers that pass ``old_homes=`` explicitly bypass this gate.
    """
    if _env_truthy("BOB_HOME_NO_MIGRATE"):
        return False
    if _env_truthy("BOB_MIGRATE_LEGACY"):
        return True
    return Path(new_home).name.lower() in CANONICAL_HOME_NAMES


def _admin_profile() -> Path:
    """Administrator profile used as a secondary legacy-home search root.

    FR #4315 / #4183: under ``BOBIVERSE_BUILD_SUITE`` (deterministic !build suites) never
    resolve the real ``C:\\Users\\Administrator`` — use the redirected ``USERPROFILE`` /
    ``HOME`` so migrate/legacy discovery cannot read or write the live digest home.
    """
    if _env_truthy("BOBIVERSE_BUILD_SUITE"):
        return _profile()
    drive = (os.environ.get("SystemDrive") or "C:").rstrip("\\/")
    return Path(drive + os.sep) / "Users" / "Administrator"


def _profile() -> Path:
    raw = (os.environ.get("USERPROFILE") or os.environ.get("HOME") or "").strip()
    return Path(raw) if raw else Path.home()


def chair_home() -> Path:
    raw = (os.environ.get("BOB_HOME") or "").strip()
    return Path(raw).expanduser() if raw else _profile() / CHAIR_NAME


def digest_home() -> Path:
    raw = (os.environ.get("BOB_DIGEST_HOME") or "").strip()
    return Path(raw).expanduser() if raw else _profile() / DIGEST_NAME


def install_root() -> Path:
    """<InstallRoot> when running from <InstallRoot>\\scripts (jeeves/bob MSI layout)."""
    return Path(__file__).resolve().parent.parent


def resolve_install_root(explicit: Path | str = "") -> Path:
    """Fleet install root: explicit argument, ``BOB_INSTALL_ROOT``, else script parent."""
    if str(explicit or "").strip():
        return Path(explicit).expanduser()
    raw = (os.environ.get("BOB_INSTALL_ROOT") or "").strip()
    if raw:
        return Path(raw).expanduser()
    return install_root()


def report_outbox_dirs(*, ear_home: Path | str = "", install_root: Path | str = "") -> list[Path]:
    """Directories ``Invoke-BobiverseHarvest -Flush`` scans for queued intake POSTs."""
    out: list[Path] = []
    seen: set[str] = set()

    def add(path: Path) -> None:
        key = str(path).replace("/", "\\").lower()
        if key in seen:
            return
        seen.add(key)
        out.append(path)

    ear = Path(ear_home).expanduser() if str(ear_home or "").strip() else None
    root = resolve_install_root(install_root)
    if ear is not None:
        add(ear / "report-outbox")
    if str(install_root or "").strip() or (os.environ.get("BOB_INSTALL_ROOT") or "").strip():
        add(root / "home" / "report-outbox")
        add(root / "report-outbox")
    elif root.is_dir():
        add(root / "home" / "report-outbox")
        add(root / "report-outbox")
    profile = _profile()
    add(profile / ".grok" / "bob" / "report-outbox")
    return out


def config_dir() -> Path:
    raw = (os.environ.get("BOB_CONFIG_DIR") or "").strip()
    return Path(raw).expanduser() if raw else install_root() / "config"


def legacy_candidates(new_home: Path, role: str = "") -> list[Path]:
    """Old homes that may hold this role's data: same profile dir, then the Administrator profile.

    ``role`` is ``chair`` | ``digest`` (else inferred from the new home's folder name, so a custom
    location such as ``<install>\\home-jeeves`` still needs an explicit role).
    """
    new_home = Path(new_home)
    name = new_home.name.lower()
    if role == "chair" or name == CHAIR_NAME:
        legacy = LEGACY_CHAIR_NAME
    elif role == "digest" or name == DIGEST_NAME:
        legacy = LEGACY_DIGEST_NAME
    else:
        return []
    out: list[Path] = []
    for base in (new_home.parent, _profile(), _admin_profile()):
        cand = Path(base) / legacy
        if cand not in out and cand.resolve() != new_home.resolve():
            out.append(cand)
    return out


def _skip(p: Path, extra_skip: frozenset[str] | None = None) -> bool:
    n = p.name
    if extra_skip and n in extra_skip:
        return True
    return n in SKIP_NAMES or n.lower().endswith(SKIP_SUFFIXES)


def _unreadable_protected(path: Path) -> bool:
    """True for a user-bound DPAPI file (``AIRC1``) this account cannot decrypt.

    The legacy ``~\\.agentic-irc-*`` homes belong to ANOTHER account (typically Administrator) than the LocalSystem service that
    runs the migration. Copying their DPAPI-protected ``identity.json`` into the service home makes the ear crash on every start
    (``CryptUnprotectData failed``, 0.1.19 on MarchHare), so such files are skipped (the service creates its own identity).
    Machine-bound ``AIRC2`` files and plain files are readable here and are copied as before.
    """
    try:
        import protect

        with open(path, "rb") as fh:
            head = fh.read(len(protect.MAGIC))
            if head != protect.MAGIC:
                return False
            rest = fh.read()
        protect._dpapi_unprotect(rest)
        return False
    except OSError:
        return True
    except Exception:  # not Windows / protect unavailable: nothing is DPAPI-bound here
        return False


def _is_outbox_file(name: str) -> bool:
    n = name.lower()
    return n in OUTBOX_BASENAMES or n.endswith("outbox.txt")


def _seal_outbox_cursors(old: Path, new_home: Path, stats: dict) -> None:
    """FR #68: after copying outbox bodies, restore or invent ``*.pos`` cursors.

    ``SKIP_SUFFIXES`` drops live ``.pos`` files. Without a cursor, ``load_outbox_pos``
    returns 0 and the chair replays the whole backlog (flood-starving +o / ChanServ).
    Prefer the legacy cursor when present; otherwise seal at EOF so history is not resent.
    """
    sealed: list[str] = stats.setdefault("outbox_pos_sealed", [])
    old = Path(old)
    new_home = Path(new_home)
    for entry in sorted(new_home.iterdir()):
        if not entry.is_file() or not _is_outbox_file(entry.name):
            continue
        pos_name = entry.name + ".pos"
        dest_pos = new_home / pos_name
        if dest_pos.is_file():
            continue
        candidates = [
            old / pos_name,
            old / (entry.stem + ".pos"),  # chair-outbox.pos next to chair-outbox.txt
        ]
        copied = False
        for src_pos in candidates:
            if src_pos.is_file():
                try:
                    shutil.copy2(src_pos, dest_pos)
                    sealed.append(pos_name)
                    copied = True
                    break
                except OSError as exc:
                    stats.setdefault("errors", []).append(f"{pos_name}: {type(exc).__name__}")
        if copied:
            continue
        try:
            dest_pos.write_text(str(entry.stat().st_size) + "\n", encoding="utf-8")
            sealed.append(pos_name)
        except OSError as exc:
            stats.setdefault("errors", []).append(f"{pos_name}: {type(exc).__name__}")


def _copy_tree(src: Path, dst: Path, stats: dict, extra_skip: frozenset[str] | None = None) -> None:
    for entry in sorted(src.iterdir()):
        if _skip(entry, extra_skip):
            continue
        target = dst / entry.name
        try:
            if entry.is_dir():
                if entry.name == "__pycache__":
                    continue
                target.mkdir(parents=True, exist_ok=True)
                _copy_tree(entry, target, stats, extra_skip)
            elif entry.is_file():
                if _unreadable_protected(entry):
                    stats["skipped_protected"].append(entry.name)
                    continue
                if target.exists():
                    stats["kept"] += 1
                    try:  # never lose the old copy when the new home already has a different file
                        if target.read_bytes() != entry.read_bytes():
                            shutil.copy2(entry, target.with_name(entry.name + ".legacy"))
                            stats["conflicts"].append(entry.name)
                    except OSError:
                        pass
                    continue
                shutil.copy2(entry, target)
                stats["copied"] += 1
                stats["names"].append(entry.name)
        except OSError as exc:
            stats["errors"].append(f"{entry.name}: {type(exc).__name__}")


def migrate_legacy(new_home: Path, old_homes: list[Path] | None = None, role: str = "") -> dict:
    """Copy the first existing legacy home into ``new_home`` once. Returns a summary dict.

    ``status``: ``migrated`` | ``already`` (marker present) | ``no-legacy`` |
    ``skipped-noncanonical`` | ``skipped-opt-out`` | ``error``.

    FR #2350: auto-discovery of ``~/.agentic-irc-*`` is skipped for non-canonical homes
    (scratch ``--home``). Pass ``old_homes=`` explicitly, or set ``BOB_MIGRATE_LEGACY=1``,
    to force a merge into a custom path.
    """
    new_home = Path(new_home)
    marker = new_home / MARKER
    if marker.is_file():
        return {"status": "already", "new": str(new_home)}
    if old_homes is None and not home_allows_legacy_migrate(new_home):
        status = "skipped-opt-out" if _env_truthy("BOB_HOME_NO_MIGRATE") else "skipped-noncanonical"
        return {"status": status, "new": str(new_home)}
    cands = old_homes if old_homes is not None else legacy_candidates(new_home, role)
    old = next((c for c in cands if Path(c).is_dir()), None)
    if old is None:
        return {"status": "no-legacy", "new": str(new_home)}
    new_home.mkdir(parents=True, exist_ok=True)
    stats = {"copied": 0, "kept": 0, "names": [], "errors": [], "conflicts": [], "skipped_protected": [], "outbox_pos_sealed": []}
    # Infer chair role from folder name when caller omits role (FR #69)
    role_l = (role or "").strip().lower()
    if not role_l and new_home.name.lower() == CHAIR_NAME:
        role_l = "chair"
    extra_skip = DIGEST_ONLY_FILES if role_l == "chair" else None
    _copy_tree(Path(old), new_home, stats, extra_skip)
    _seal_outbox_cursors(Path(old), new_home, stats)
    summary = {
        "status": "error" if stats["errors"] and not stats["copied"] else "migrated",
        "old": str(old),
        "new": str(new_home),
        "copied": stats["copied"],
        "kept_existing": stats["kept"],
        "key_files": [n for n in KEY_FILES if n in stats["names"]],
        "secret_files": [n for n in SECRET_NAMES if n in stats["names"]],
        "outbox_pos_sealed": list(stats.get("outbox_pos_sealed") or [])[:20],
        "conflicts": stats["conflicts"][:20],
        "skipped_protected": stats["skipped_protected"][:20],
        "errors": stats["errors"][:10],
        "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "note": "old home left untouched as backup",
    }
    if summary["status"] == "migrated":
        try:
            marker.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        except OSError:
            pass
    return summary


def migrate_secrets_to_config(
    cfg: Path, profiles: list[Path] | None = None, homes: list[Path] | None = None
) -> list[str]:
    """Copy the OPTIONAL github.token into the install config dir from ``<profile>\\.grok\\bob``
    or from the (migrated) chair/digest homes. (v0.1.16: report.secret is no longer used or copied.)

    Never overwrites. Returns the names copied (values are never read into logs).
    """
    cfg = Path(cfg)
    got: list[str] = []
    profs = profiles if profiles is not None else [
        _profile(),
        _admin_profile(),
    ]
    for name in ("github.token",):
        dst = cfg / name
        if dst.is_file():
            continue
        sources = [Path(prof) / ".grok" / "bob" / name for prof in profs]
        sources += [Path(h) / name for h in (homes or [])]
        for src in sources:
            if src.is_file():
                cfg.mkdir(parents=True, exist_ok=True)
                try:
                    shutil.copy2(src, dst)
                    got.append(name)
                except OSError:
                    continue
                break
    return got


def ensure_homes(chair: Path | None = None, digest: Path | None = None, log=print) -> list[dict]:
    """First-start hook: migrate chair + digest homes (idempotent)."""
    out = []
    for h, role in ((chair, "chair"), (digest, "digest")):
        if h is None:
            continue
        res = migrate_legacy(Path(h), role=role)
        out.append(res)
        if res["status"] == "migrated":
            log(
                f"INFO home-migration {res['old']} -> {res['new']} copied={res['copied']} "
                f"key={','.join(res['key_files']) or '-'} secrets={','.join(res['secret_files']) or '-'} "
                "(old home kept as backup)"
            )
            if res.get("skipped_protected"):
                log(
                    f"INFO home-migration skipped DPAPI-bound files this account cannot decrypt: "
                    f"{','.join(res['skipped_protected'])} (a fresh one is created)"
                )
        elif res["status"] in ("skipped-noncanonical", "skipped-opt-out"):
            log(
                f"INFO home-migration skipped {res['status']} new={res['new']} "
                "(explicit scratch --home stays isolated; set BOB_MIGRATE_LEGACY=1 to opt in)"
            )
        elif res["status"] == "error":
            log(f"WARN home-migration {res.get('old')} -> {res['new']} errors={res['errors']}")
    return out


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description="bobiverse home migration")
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("migrate")
    m.add_argument("--chair-home", default="")
    m.add_argument("--digest-home", default="")
    m.add_argument("--config-dir", default="")
    a = ap.parse_args(argv)
    chair = Path(a.chair_home) if a.chair_home else None
    digest = Path(a.digest_home) if a.digest_home else None
    ensure_homes(chair, digest)
    if a.config_dir:
        names = migrate_secrets_to_config(Path(a.config_dir), homes=[h for h in (chair, digest) if h])
        if names:
            print(f"INFO config secrets copied from .grok\\bob: {','.join(names)} -> {a.config_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
