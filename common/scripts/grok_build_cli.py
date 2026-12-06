"""Fleet Grok Build CLI install path and seat launcher resolution (FR #11395)."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any

GROK_BUILD_SUBDIR = Path("tools") / "grok-build"
GROK_BUILD_EXE_NAME = "agent.exe"
MANIFEST_FILE = "grok-build-cli.manifest.json"
STATE_FILE = "grok-build-cli.json"

PROHIBITED_LAUNCHER_NAMES = frozenset({"grok.exe"})
CURSOR_LAUNCHER_MARKERS = ("cursor-agent", "agent.cmd")


def fleet_grok_build_exe(install_root: Path | str) -> Path:
    return Path(install_root) / GROK_BUILD_SUBDIR / GROK_BUILD_EXE_NAME


def fleet_grok_build_manifest(install_root: Path | str) -> Path:
    return Path(install_root) / GROK_BUILD_SUBDIR / MANIFEST_FILE


def programdata_state_path() -> Path:
    root = Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "Bobiverse"
    return root / STATE_FILE


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def load_manifest(path: Path) -> dict[str, Any]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("manifest must be an object")
    return raw


def verify_installed_cli(install_root: Path | str) -> dict[str, Any]:
    """Return ok/path/version/sha256/error for the fleet tree under install_root."""
    root = Path(install_root)
    exe = fleet_grok_build_exe(root)
    manifest_path = fleet_grok_build_manifest(root)
    out: dict[str, Any] = {
        "ok": False,
        "install_root": str(root),
        "path": str(exe),
        "version": None,
        "sha256": None,
        "error": None,
    }
    if not exe.is_file():
        out["error"] = "missing-fleet-grok-build-exe"
        return out
    if not manifest_path.is_file():
        out["error"] = "missing-grok-build-manifest"
        return out
    try:
        manifest = load_manifest(manifest_path)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        out["error"] = f"manifest-invalid:{exc}"
        return out
    expected = str(manifest.get("exe_sha256") or "").strip().lower()
    if len(expected) != 64:
        out["error"] = "manifest-missing-exe_sha256"
        return out
    try:
        got = sha256_file(exe)
    except OSError as exc:
        out["error"] = f"exe-unreadable:{exc}"
        return out
    if got != expected:
        out["error"] = f"sha256-mismatch:got={got[:12]} expected={expected[:12]}"
        return out
    out["ok"] = True
    out["sha256"] = got
    out["version"] = manifest.get("version")
    return out


def is_prohibited_seat_launcher(exe: str | Path | None) -> bool:
    if not exe:
        return False
    path = Path(str(exe))
    name = path.name.lower()
    if name in PROHIBITED_LAUNCHER_NAMES:
        return True
    low = str(path).lower().replace("/", "\\")
    if name == "agent.cmd":
        return True
    for marker in CURSOR_LAUNCHER_MARKERS:
        if marker in low and name != GROK_BUILD_EXE_NAME.lower():
            return True
    return False


def resolve_fleet_grok_build_exe(
    install_root: Path | str | None,
    *,
    require_verified: bool = True,
) -> Path | None:
    if not install_root:
        return None
    check = verify_installed_cli(install_root)
    if require_verified and not check.get("ok"):
        return None
    exe = Path(str(check.get("path") or fleet_grok_build_exe(install_root)))
    return exe if exe.is_file() else None


def seat_grok_launcher_record(
    install_root: Path | str | None,
    env: dict[str, str] | None = None,
) -> dict[str, Any]:
    """What a Grok seat should start: fleet Grok Build CLI only when verified."""
    e = os.environ if env is None else env
    record: dict[str, Any] = {
        "launcher": None,
        "cli": "Grok Build",
        "ok": False,
        "prohibited": False,
        "error": None,
    }
    fleet = resolve_fleet_grok_build_exe(install_root, require_verified=True)
    if fleet is not None:
        record["launcher"] = str(fleet)
        record["ok"] = not is_prohibited_seat_launcher(fleet)
        record["prohibited"] = is_prohibited_seat_launcher(fleet)
        if record["prohibited"]:
            record["error"] = "fleet-launcher-prohibited"
        return record
    # Legacy profile agent.exe is not an acceptable digest-machine seat launcher (FR #11395).
    profile = (e.get("USERPROFILE") or "").strip()
    legacy = Path(profile) / ".grok" / "bin" / "agent.exe" if profile else None
    legacy_grok = Path(profile) / ".grok" / "bin" / "grok.exe" if profile else None
    if legacy_grok and legacy_grok.is_file():
        record["launcher"] = str(legacy_grok)
        record["prohibited"] = True
        record["error"] = "legacy-grok-exe"
        return record
    if legacy and legacy.is_file():
        record["launcher"] = str(legacy)
        record["prohibited"] = True
        record["error"] = "legacy-profile-agent-not-fleet"
        return record
    record["error"] = "grok-build-cli-missing"
    return record


def install_cli_from_artifact(
    install_root: Path | str,
    artifact_dir: Path | str,
    *,
    dry_run: bool = False,
) -> dict[str, Any]:
    art = Path(artifact_dir)
    root = Path(install_root)
    exe_src = art / GROK_BUILD_EXE_NAME
    manifest_src = art / MANIFEST_FILE
    if not exe_src.is_file():
        return {"ok": False, "error": f"missing {GROK_BUILD_EXE_NAME} in artifact"}
    if not manifest_src.is_file():
        return {"ok": False, "error": f"missing {MANIFEST_FILE} in artifact"}
    try:
        manifest = load_manifest(manifest_src)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        return {"ok": False, "error": f"artifact-manifest:{exc}"}
    expected = str(manifest.get("exe_sha256") or "").strip().lower()
    if len(expected) != 64:
        return {"ok": False, "error": "artifact-manifest-missing-exe_sha256"}
    try:
        got = sha256_file(exe_src)
    except OSError as exc:
        return {"ok": False, "error": f"artifact-exe:{exc}"}
    if got != expected:
        return {"ok": False, "error": "artifact-sha256-mismatch"}
    dest_dir = root / GROK_BUILD_SUBDIR
    dest_exe = dest_dir / GROK_BUILD_EXE_NAME
    dest_manifest = dest_dir / MANIFEST_FILE
    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "install_root": str(root),
            "path": str(dest_exe),
            "version": manifest.get("version"),
            "sha256": got,
        }
    dest_dir.mkdir(parents=True, exist_ok=True)
    data = exe_src.read_bytes()
    dest_exe.write_bytes(data)
    dest_manifest.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    verify = verify_installed_cli(root)
    state = {
        "v": 1,
        "install_root": str(root),
        "path": str(dest_exe),
        "version": manifest.get("version"),
        "sha256": got,
        "installed_at": __import__("datetime").datetime.now(
            __import__("datetime").timezone.utc
        ).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    state_path = programdata_state_path()
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    return {"ok": bool(verify.get("ok")), "verify": verify, "state": str(state_path)}


def _cli(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="grok_build_cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    check = sub.add_parser("check", help="Verify fleet Grok Build CLI under install root")
    check.add_argument("--install-root", required=True)
    seat = sub.add_parser("seat-record", help="Recorded Grok seat launcher")
    seat.add_argument("--install-root", required=True)
    inst = sub.add_parser("install", help="Install from artifact directory")
    inst.add_argument("--install-root", required=True)
    inst.add_argument("--artifact-dir", required=True)
    inst.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    if args.cmd == "check":
        doc = verify_installed_cli(args.install_root)
        print(json.dumps(doc, sort_keys=True))
        return 0 if doc.get("ok") else 1
    if args.cmd == "seat-record":
        doc = seat_grok_launcher_record(args.install_root)
        print(json.dumps(doc, sort_keys=True))
        return 0 if doc.get("ok") and not doc.get("prohibited") else 1
    if args.cmd == "install":
        doc = install_cli_from_artifact(
            args.install_root, args.artifact_dir, dry_run=bool(args.dry_run)
        )
        print(json.dumps(doc, sort_keys=True))
        return 0 if doc.get("ok") else 1
    return 2


if __name__ == "__main__":
    raise SystemExit(_cli())