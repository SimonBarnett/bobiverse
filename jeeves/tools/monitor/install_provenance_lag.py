#!/usr/bin/env python3
"""FR #10551: token-free bob/jeeves install provenance lag vs origin/main tip.

EXIT 0: install at tip or within threshold, or soft-ok on non-install / unknown hosts.
EXIT 1: provenance or worktree lags tip beyond threshold (fingerprint
  ``install_sha_behind_tip:<machine>:<behind_n>``), or FR #10552 root MANIFEST disagrees
  with ``scripts\\provenance.txt`` (``install_manifest_ear_drift:<machine>``).
EXIT 2: error (bad fixture).

Does not mutate installs. Fixture: ``JEEVES_INSTALL_PROVENANCE_LAG_FIXTURE`` JSON:
  {"machine":"flamingo","behind_n":2506,"threshold":50}
Optional env:
  BOB_INSTALL_ROOT, JEEVES_INSTALL_ROOT
  BOB_INSTALL_PROVENANCE_LAG_THRESHOLD (default 50)
  BOB_INSTALL_PROVENANCE_SKIP_FETCH=1
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

from _common import EXIT_ERROR, EXIT_FINDING, EXIT_OK, run_check

DEFAULT_BOB_INSTALL = Path(r"C:\ai\bob")
DEFAULT_JEEVES_INSTALL = Path(r"C:\ai\jeeves")
DEFAULT_THRESHOLD = 50
DEFAULT_BRANCH = "main"
_SHA_RE = re.compile(r"^[0-9a-f]{7,40}$", re.I)


def fingerprint_for(machine: str, behind_n: int) -> str:
    mid = (machine or "unknown").strip().lower() or "unknown"
    return f"install_sha_behind_tip:{mid}:{int(behind_n)}"


def fingerprint_manifest_ear_drift(machine: str) -> str:
    mid = (machine or "unknown").strip().lower() or "unknown"
    return f"install_manifest_ear_drift:{mid}"


def _bob_install_root_identity():
    repo = Path(__file__).resolve().parents[2].parent
    common_scripts = repo / "common" / "scripts"
    if common_scripts.is_dir() and str(common_scripts) not in sys.path:
        sys.path.insert(0, str(common_scripts))
    import bob_install_root_identity as biri  # noqa: WPS433

    return biri


def _local_machine_id() -> str:
    raw = (
        os.environ.get("DIGEST_ID")
        or os.environ.get("BOB_MACHINE_ID")
        or os.environ.get("COMPUTERNAME")
        or ""
    ).strip()
    if not raw:
        return "unknown"
    try:
        import bobreport

        return bobreport.fold_machine_id(raw) or raw.lower()
    except Exception:
        return raw.lower()


def parse_provenance_source_commit(prov_path: Path) -> str | None:
    if not prov_path.is_file():
        return None
    text = prov_path.read_text(encoding="utf-8-sig", errors="replace")
    for line in text.splitlines():
        m = re.match(r"^source_commit=([0-9a-fA-F]{7,40})\s*$", line.strip())
        if m:
            return m.group(1).lower()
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
    if raw is None:
        return None
    sha = str(raw).strip().lower()
    return sha if _SHA_RE.match(sha) else None


def _git(
    repo: Path,
    args: list[str],
    *,
    timeout: int = 45,
) -> tuple[int, str]:
    try:
        p = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return -1, ""
    out = (p.stdout or "").strip()
    if not out and p.stderr:
        out = (p.stderr or "").strip()
    return p.returncode, out


def git_tip_sha(repo: Path, branch: str = DEFAULT_BRANCH) -> str | None:
    code, out = _git(repo, ["rev-parse", f"origin/{branch}"])
    if code == 0 and _SHA_RE.match(out):
        return out.lower()
    code, out = _git(repo, ["rev-parse", "HEAD"])
    if code == 0 and _SHA_RE.match(out):
        return out.lower()
    return None


def maybe_fetch(repo: Path, branch: str = DEFAULT_BRANCH) -> None:
    if (os.environ.get("BOB_INSTALL_PROVENANCE_SKIP_FETCH") or "").strip().lower() in (
        "1",
        "true",
        "yes",
    ):
        return
    _git(repo, ["fetch", "--quiet", "origin", branch], timeout=120)


def commits_behind(repo: Path, commit: str, tip: str | None = None) -> int | None:
    commit = (commit or "").strip().lower()
    if not commit or not _SHA_RE.match(commit):
        return None
    if tip is None:
        tip = git_tip_sha(repo)
    if not tip:
        return None
    if commit == tip or (len(commit) < 40 and tip.startswith(commit)):
        return 0
    code, out = _git(repo, ["rev-list", "--count", f"{commit}..{tip}"])
    if code != 0 or not out.isdigit():
        return None
    return int(out)


def worktree_behind_tip(repo: Path, tip: str | None = None) -> int | None:
    code, head = _git(repo, ["rev-parse", "HEAD"])
    if code != 0 or not _SHA_RE.match(head):
        return None
    return commits_behind(repo, head, tip=tip)


def lag_threshold() -> int:
    raw = (os.environ.get("BOB_INSTALL_PROVENANCE_LAG_THRESHOLD") or "").strip()
    if raw.isdigit():
        return max(0, int(raw))
    return DEFAULT_THRESHOLD


def is_bob_install(root: Path) -> bool:
    if not root.is_dir():
        return False
    markers = (
        root / "worker" / "bob-worker.exe",
        root / "scripts" / "bob-ear.exe",
        root / "scripts" / "bob-worker.exe",
        root / "MANIFEST.json",
    )
    return any(p.is_file() for p in markers)


def is_jeeves_install(root: Path) -> bool:
    if not root.is_dir():
        return False
    return (root / "jeeves.exe").is_file() or (root / "MANIFEST.json").is_file()


def resolve_bob_install() -> Path:
    raw = (os.environ.get("BOB_INSTALL_ROOT") or "").strip()
    return Path(raw) if raw else DEFAULT_BOB_INSTALL


def resolve_jeeves_install() -> Path:
    raw = (os.environ.get("JEEVES_INSTALL_ROOT") or os.environ.get("JEEVES_HOME") or "").strip()
    return Path(raw) if raw else DEFAULT_JEEVES_INSTALL


def collect_sources(root: Path, product: str) -> dict[str, Any]:
    """Measure lag for one install tree (git worktree + MANIFEST + ear provenance)."""
    out: dict[str, Any] = {"product": product, "root": str(root)}
    if not root.is_dir():
        out["reason"] = "missing"
        return out
    git_dir = root / ".git"
    if not git_dir.exists():
        out["reason"] = "no_git"
    else:
        maybe_fetch(root)
        tip = git_tip_sha(root)
        if tip:
            out["tip"] = tip[:12]
            out["tip_full"] = tip
        wb = worktree_behind_tip(root, tip=tip)
        if wb is not None:
            out["worktree_behind"] = wb
    manifest = root / "MANIFEST.json"
    tip_sha: str | None = out.get("tip_full") if isinstance(out.get("tip_full"), str) else None
    if git_dir.exists() and not tip_sha:
        tip_sha = git_tip_sha(root)
        if tip_sha:
            out["tip"] = tip_sha[:12]
            out["tip_full"] = tip_sha
    m_sha = parse_manifest_source_commit(manifest)
    if m_sha:
        out["manifest_commit"] = m_sha[:12]
        if tip_sha:
            mb = commits_behind(root, m_sha, tip=tip_sha)
            if mb is not None:
                out["manifest_behind"] = mb
    prov_paths = (
        root / "scripts" / "provenance.txt",
        root / "provenance.txt",
        root / "jeeves" / "provenance.txt",
    )
    for prov in prov_paths:
        p_sha = parse_provenance_source_commit(prov)
        if p_sha:
            out["ear_commit"] = p_sha[:12]
            if tip_sha:
                eb = commits_behind(root, p_sha, tip=tip_sha)
                if eb is not None:
                    out["ear_behind"] = eb
            break
    return out


def max_behind(sources: list[dict[str, Any]]) -> tuple[int, str]:
    best = 0
    label = ""
    for src in sources:
        for key in ("worktree_behind", "manifest_behind", "ear_behind"):
            val = src.get(key)
            if isinstance(val, int) and val > best:
                best = val
                label = f"{src.get('product')}:{key}"
    return best, label


def evaluate_fixture(doc: dict[str, Any], machine: str, threshold: int) -> tuple[dict[str, Any], int]:
    behind = doc.get("behind_n")
    if behind is None:
        behind = doc.get("behind")
    try:
        behind_n = int(behind)
    except (TypeError, ValueError):
        return (
            {
                "ok": False,
                "fr": 10551,
                "source": "fixture",
                "findings": ["fixture missing behind_n"],
            },
            EXIT_ERROR,
        )
    fix_mid = str(doc.get("machine") or machine)
    thr = int(doc.get("threshold", threshold))
    if behind_n > thr:
        fp = fingerprint_for(fix_mid, behind_n)
        findings = [
            f"install provenance lag behind={behind_n} threshold={thr} ({fp})"
        ]
        return (
            {
                "ok": False,
                "fr": 10551,
                "source": "fixture",
                "machine": fix_mid,
                "behind_n": behind_n,
                "threshold": thr,
                "fingerprint": fp,
                "fingerprints": [fp],
                "findings": findings,
            },
            EXIT_FINDING,
        )
    return (
        {
            "ok": True,
            "fr": 10551,
            "source": "fixture",
            "machine": fix_mid,
            "behind_n": behind_n,
            "threshold": thr,
            "findings": [],
        },
        EXIT_OK,
    )


def check(args: Any) -> tuple[dict[str, Any], int]:
    machine = _local_machine_id()
    threshold = lag_threshold()
    fix = (os.environ.get("JEEVES_INSTALL_PROVENANCE_LAG_FIXTURE") or "").strip()
    if fix:
        try:
            doc = json.loads(Path(fix).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            return (
                {
                    "ok": False,
                    "fr": 10551,
                    "source": "fixture",
                    "findings": [f"fixture read failed: {type(exc).__name__}"],
                },
                EXIT_ERROR,
            )
        return evaluate_fixture(doc, machine, threshold)

    bob_root = resolve_bob_install()
    jeeves_root = resolve_jeeves_install()
    bob = is_bob_install(bob_root)
    jeeves = is_jeeves_install(jeeves_root)
    if not bob and not jeeves:
        return (
            {
                "ok": True,
                "soft_ok": True,
                "reason": "non_install_host",
                "fr": 10551,
                "machine": machine,
                "findings": [],
            },
            EXIT_OK,
        )

    sources: list[dict[str, Any]] = []
    if bob:
        sources.append(collect_sources(bob_root, "bob"))
    if jeeves and jeeves_root != bob_root:
        sources.append(collect_sources(jeeves_root, "jeeves"))

    if bob:
        try:
            biri = _bob_install_root_identity()
            drift_doc = biri.manifest_ear_drift(bob_root)
            if drift_doc.get("drift"):
                fp_drift = fingerprint_manifest_ear_drift(machine)
                findings = [
                    (
                        "install root MANIFEST/provenance disagrees with scripts\\provenance.txt "
                        f"ear={drift_doc.get('ear_commit')} "
                        f"manifest={drift_doc.get('manifest_commit')} "
                        f"root_prov={drift_doc.get('root_provenance_commit')} ({fp_drift})"
                    )
                ]
                return (
                    {
                        "ok": False,
                        "fr": 10552,
                        "machine": machine,
                        "manifest_ear_drift": drift_doc,
                        "sources": sources,
                        "fingerprint": fp_drift,
                        "fingerprints": [fp_drift],
                        "findings": findings,
                    },
                    EXIT_FINDING,
                )
        except Exception as exc:
            return (
                {
                    "ok": False,
                    "fr": 10552,
                    "machine": machine,
                    "findings": [f"manifest_ear_drift check error: {type(exc).__name__}"],
                },
                EXIT_ERROR,
            )

    behind_n, driver = max_behind(sources)
    measurable = any(
        k in s for s in sources for k in ("worktree_behind", "manifest_behind", "ear_behind")
    )
    if not measurable:
        return (
            {
                "ok": True,
                "soft_ok": True,
                "reason": "no_measurable_provenance",
                "fr": 10551,
                "machine": machine,
                "sources": sources,
                "findings": [],
            },
            EXIT_OK,
        )

    if behind_n > threshold:
        fp = fingerprint_for(machine, behind_n)
        findings = [
            (
                f"install provenance lag behind={behind_n} threshold={threshold} "
                f"driver={driver} ({fp})"
            )
        ]
        return (
            {
                "ok": False,
                "fr": 10551,
                "machine": machine,
                "behind_n": behind_n,
                "threshold": threshold,
                "driver": driver,
                "sources": sources,
                "fingerprint": fp,
                "fingerprints": [fp],
                "findings": findings,
            },
            EXIT_FINDING,
        )

    return (
        {
            "ok": True,
            "fr": 10551,
            "machine": machine,
            "behind_n": behind_n,
            "threshold": threshold,
            "sources": sources,
            "findings": [],
        },
        EXIT_OK,
    )


def main(argv=None) -> int:
    return run_check(
        "install_provenance_lag",
        "FR #10551 bob/jeeves install provenance lag vs origin/main",
        check,
        argv,
    )


if __name__ == "__main__":
    raise SystemExit(main())