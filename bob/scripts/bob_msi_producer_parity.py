# -*- coding: utf-8 -*-
"""FR #11426: verify bob MSI stage exes match standalone producer artifacts.

Maps the six shipped product executables to producer artifact layouts and
compares SHA-256 on a pack stage. Hash expectations come from producer-native
provenance (provenance.txt, MANIFEST.json, manifest.txt, or *.sha256 sidecars).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

FR = "11426"

_SHA_RE = re.compile(r"^[0-9a-f]{64}$")
_PROV_KV = re.compile(r"^\s*([A-Za-z0-9_]+)\s*=\s*(\S+)\s*$")


@dataclass(frozen=True)
class StageExeSpec:
    """One executable that must appear byte-identical in the bob MSI stage."""

    producer_id: str
    artifact_exe_name: str
    stage_relpath: str


# Fixed stage paths for the six bob MSI product exes (FR #11426 research table).
STAGE_EXE_SPECS: tuple[StageExeSpec, ...] = (
    StageExeSpec("ear", "bob-ear.exe", "scripts/bob-ear.exe"),
    StageExeSpec("worker", "bob-worker.exe", "worker/bob-worker.exe"),
    StageExeSpec("tray", "bob-tray.exe", "tools/bob-tray.exe"),
    StageExeSpec("tray", "bob-about.exe", "tools/bob-about.exe"),
    StageExeSpec("status", "bob-status.exe", "tools/bob-status.exe"),
    StageExeSpec("watcher", "Watch-AgentHealth.exe", "Watch-AgentHealth/Watch-AgentHealth.exe"),
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest().lower()


def _norm_hash(value: str) -> str:
    v = (value or "").strip().lower()
    if not _SHA_RE.match(v):
        raise ValueError("expected 64-char sha256, got %r" % value)
    return v


def _parse_provenance_kv(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not path.is_file():
        return out
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = _PROV_KV.match(line)
        if m:
            out[m.group(1)] = m.group(2)
    return out


def _hash_from_sidecar(stage: Path, exe_name: str) -> str | None:
    side = stage / ("%s.sha256" % exe_name)
    if not side.is_file():
        return None
    first = side.read_text(encoding="ascii", errors="replace").split(None, 1)
    if not first:
        return None
    try:
        return _norm_hash(first[0])
    except ValueError:
        return None


def _hash_from_manifest_json(stage: Path, exe_name: str) -> str | None:
    man = stage / "MANIFEST.json"
    if not man.is_file():
        return None
    try:
        raw = json.loads(man.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError:
        return None
    if isinstance(raw, dict):
        if raw.get("exe_name") == exe_name and raw.get("exe_sha256"):
            return _norm_hash(str(raw["exe_sha256"]))
        files = raw.get("files")
        if isinstance(files, dict):
            for key in (exe_name, "tools/%s" % exe_name, "tools\\%s" % exe_name):
                if key in files and files[key]:
                    return _norm_hash(str(files[key]))
    return None


def _hash_from_manifest_txt(stage: Path, exe_name: str) -> str | None:
    for name in ("manifest.txt", "manifest.sha256"):
        man = stage / name
        if not man.is_file():
            continue
        in_files = False
        for line in man.read_text(encoding="ascii", errors="replace").splitlines():
            line = line.strip()
            if line == "---":
                in_files = True
                continue
            if not in_files:
                continue
            parts = line.split("\t")
            if len(parts) != 3:
                continue
            rel, _size, digest = parts
            rel = rel.strip().replace("\\", "/")
            if rel == exe_name or rel.endswith("/%s" % exe_name):
                return _norm_hash(digest)
    return None


def expected_exe_hash(artifact_dir: Path, exe_name: str) -> str:
    """Return producer-trusted SHA-256 for one exe inside a downloaded artifact tree."""
    stage = Path(artifact_dir)
    if not stage.is_dir():
        raise SystemExit("artifact dir missing: %s" % stage)
    exe = stage / exe_name
    if not exe.is_file():
        found = next(stage.rglob(exe_name), None)
        if found is None or not found.is_file():
            raise SystemExit("artifact missing %s under %s" % (exe_name, stage))
        exe = found
        stage = exe.parent

    prov = _parse_provenance_kv(stage / "provenance.txt")
    prov_exe = (prov.get("exe_name") or "").strip()
    if prov.get("exe_sha256") and (not prov_exe or prov_exe == exe_name):
        return _norm_hash(prov["exe_sha256"])

    for reader in (
        lambda: _hash_from_manifest_json(stage, exe_name),
        lambda: _hash_from_manifest_txt(stage, exe_name),
        lambda: _hash_from_sidecar(stage, exe_name),
    ):
        got = reader()
        if got:
            return got

    # Fall back: hash the artifact bytes (still deterministic; weaker provenance signal).
    return sha256_file(exe)


def expected_stage_hashes(artifact_dirs: dict[str, Path]) -> dict[str, str]:
    """Build stage_relpath -> expected sha256 from per-producer artifact roots."""
    out: dict[str, str] = {}
    for spec in STAGE_EXE_SPECS:
        art = artifact_dirs.get(spec.producer_id)
        if art is None:
            raise SystemExit("missing artifact dir for producer %s" % spec.producer_id)
        digest = expected_exe_hash(art, spec.artifact_exe_name)
        out[spec.stage_relpath.replace("\\", "/")] = digest
    return out


def verify_stage_against_expected(stage_dir: Path, expected: dict[str, str]) -> None:
    """Exit nonzero semantics via SystemExit when any mapped exe mismatches."""
    root = Path(stage_dir)
    if not root.is_dir():
        raise SystemExit("stage dir missing: %s" % root)
    bad: list[str] = []
    for relpath, want in sorted(expected.items()):
        want = _norm_hash(want)
        path = root / Path(relpath.replace("/", "\\"))
        if not path.is_file():
            bad.append("%s missing" % relpath)
            continue
        got = sha256_file(path)
        if got != want:
            bad.append(
                "%s mismatch expected=%s actual=%s" % (relpath, want[:12], got[:12])
            )
    if bad:
        raise SystemExit(
            "FR #%s stage producer parity failed: %s" % (FR, "; ".join(bad))
        )


def verify_stage_with_artifacts(stage_dir: Path, artifact_dirs: dict[str, Path]) -> None:
    expected = expected_stage_hashes(artifact_dirs)
    verify_stage_against_expected(stage_dir, expected)


def _load_json_dirs(path: Path) -> dict[str, Path]:
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(raw, dict):
        raise SystemExit("artifact map must be a JSON object")
    return {str(k): Path(str(v)) for k, v in raw.items()}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="FR #11426 bob MSI producer/stage parity")
    sub = p.add_subparsers(dest="cmd", required=True)

    e = sub.add_parser("expected", help="print expected stage hashes from artifact dirs JSON")
    e.add_argument("--artifacts-json", required=True, help='{"ear":"...","worker":"...",...}')

    v = sub.add_parser("verify-stage", help="verify pack stage against artifact dirs JSON")
    v.add_argument("--stage", required=True)
    v.add_argument("--artifacts-json", required=True)

    f = sub.add_parser("verify-fixture", help="verify stage against explicit expected JSON")
    f.add_argument("--stage", required=True)
    f.add_argument("--expected-json", required=True)

    args = p.parse_args(argv)
    if args.cmd == "expected":
        dirs = _load_json_dirs(Path(args.artifacts_json))
        print(json.dumps(expected_stage_hashes(dirs), indent=2, sort_keys=True))
        return 0
    if args.cmd == "verify-stage":
        dirs = _load_json_dirs(Path(args.artifacts_json))
        verify_stage_with_artifacts(Path(args.stage), dirs)
        print("ok FR #%s stage producer parity" % FR)
        return 0
    if args.cmd == "verify-fixture":
        expected = json.loads(Path(args.expected_json).read_text(encoding="utf-8-sig"))
        verify_stage_against_expected(Path(args.stage), expected)
        print("ok FR #%s fixture parity" % FR)
        return 0
    return 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        print("bob_msi_producer_parity error: %s" % exc, file=sys.stderr)
        raise SystemExit(1)