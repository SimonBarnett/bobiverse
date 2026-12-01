"""FR #10552: align install-root MANIFEST/provenance with live ear provenance."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

_SHA_RE = re.compile(r"^[0-9a-f]{7,40}$", re.I)
_PROV_RE = re.compile(r"^source_commit=([0-9a-fA-F]{7,40})\s*$")


def normalize_sha(sha: str | None) -> str | None:
    if sha is None:
        return None
    raw = str(sha).strip().lower()
    if not raw or not _SHA_RE.match(raw):
        return None
    return raw


def shas_match(a: str | None, b: str | None) -> bool:
    left = normalize_sha(a)
    right = normalize_sha(b)
    if not left or not right:
        return False
    n = min(len(left), len(right))
    return left[:n] == right[:n]


def parse_provenance_source_commit(prov_path: Path) -> str | None:
    if not prov_path.is_file():
        return None
    text = prov_path.read_text(encoding="utf-8-sig", errors="replace")
    for line in text.splitlines():
        m = _PROV_RE.match(line.strip())
        if m:
            return normalize_sha(m.group(1))
    return None


def parse_manifest_source_commit(manifest_path: Path) -> str | None:
    if not manifest_path.is_file():
        return None
    try:
        doc = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(doc, dict):
        return None
    raw = doc.get("source_commit") or doc.get("sourceCommit")
    return normalize_sha(str(raw) if raw is not None else None)


def ear_provenance_path(install_root: Path) -> Path:
    return install_root / "scripts" / "provenance.txt"


def manifest_ear_drift(install_root: Path) -> dict[str, Any]:
    """Compare install-root MANIFEST source_commit to scripts\\provenance.txt ear commit."""
    root = Path(install_root)
    ear = parse_provenance_source_commit(ear_provenance_path(root))
    manifest = parse_manifest_source_commit(root / "MANIFEST.json")
    root_prov = parse_provenance_source_commit(root / "provenance.txt")
    drift = False
    reasons: list[str] = []
    if ear and manifest and not shas_match(ear, manifest):
        drift = True
        reasons.append("manifest_vs_ear")
    if ear and root_prov and not shas_match(ear, root_prov):
        drift = True
        reasons.append("root_provenance_vs_ear")
    return {
        "ear_commit": ear[:12] if ear else None,
        "ear_commit_full": ear,
        "manifest_commit": manifest[:12] if manifest else None,
        "manifest_commit_full": manifest,
        "root_provenance_commit": root_prov[:12] if root_prov else None,
        "root_provenance_commit_full": root_prov,
        "drift": drift,
        "reasons": reasons,
    }


def fingerprint_manifest_ear_drift(machine: str) -> str:
    mid = (machine or "unknown").strip().lower() or "unknown"
    return f"install_manifest_ear_drift:{mid}"