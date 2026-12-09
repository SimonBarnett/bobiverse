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
  BOB_INSTALL_PROVENANCE_ALLOW_EPHEMERAL=1 (unit tests only; pytest temp roots)
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Optional

from _common import (
    EXIT_ERROR,
    EXIT_FINDING,
    EXIT_OK,
    _is_ephemeral_test_home,
    find_upward_file,
    run_check,
)
from monitor_tip_sync import monitor_tree_behind, resolve_bobiverse_git_repo

DEFAULT_BOB_INSTALL = Path(r"C:\ai\bob")
DEFAULT_JEEVES_INSTALL = Path(r"C:\ai\jeeves")
DEFAULT_THRESHOLD = 50
DEFAULT_BRANCH = "main"
_SHA_RE = re.compile(r"^[0-9a-f]{7,40}$", re.I)
REPO = "SimonBarnett/bobiverse"


def allow_ephemeral_install_check(env: Optional[dict] = None) -> bool:
    env = os.environ if env is None else env
    raw = (env.get("BOB_INSTALL_PROVENANCE_ALLOW_EPHEMERAL") or "").strip().lower()
    return raw in ("1", "true", "yes")


def ephemeral_install_roots(
    bob_root: Path,
    jeeves_root: Path,
    *,
    bob: bool,
    jeeves: bool,
) -> list[str]:
    """Pytest/GHA temp install trees must not file fleet-install FRs (FR #14058)."""
    roots: list[str] = []
    if bob and _is_ephemeral_test_home(bob_root):
        roots.append(str(bob_root))
    if jeeves and jeeves_root != bob_root and _is_ephemeral_test_home(jeeves_root):
        roots.append(str(jeeves_root))
    return roots


def file_intake_enabled(env: Optional[dict] = None) -> bool:
    env = os.environ if env is None else env
    raw = (env.get("BOB_INSTALL_PROVENANCE_LAG_FILE") or "1").strip().lower()
    return raw not in ("0", "false", "no", "off")


def _intake_stamp_path(machine: str) -> Path:
    root = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "Bobiverse" / "monitor"
    root.mkdir(parents=True, exist_ok=True)
    return root / f"install_provenance_lag-{machine}.json"


def intake_cooldown_ok(machine: str, *, hours: float = 6.0) -> bool:
    path = _intake_stamp_path(machine)
    if not path.is_file():
        return True
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        ts = float(doc.get("ts") or 0)
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        return True
    return (time.time() - ts) >= hours * 3600.0


def mark_intake_filed(machine: str, hint: str = "") -> None:
    path = _intake_stamp_path(machine)
    path.write_text(
        json.dumps({"ts": time.time(), "machine": machine, "hint": hint}, separators=(",", ":")),
        encoding="utf-8",
    )


def resolve_report_script() -> Path | None:
    found = find_upward_file(
        Path(__file__).resolve().parent,
        "common",
        "scripts",
        "Report-BobiverseIntakeIssue.ps1",
        max_levels=8,
    )
    if found:
        return found
    for cand in (
        Path(r"C:\ai\bob\common\scripts\Report-BobiverseIntakeIssue.ps1"),
        Path(r"D:\ai\bob\common\scripts\Report-BobiverseIntakeIssue.ps1"),
    ):
        if cand.is_file():
            return cand
    return None


def _import_chair_file():
    repo = Path(__file__).resolve().parents[2].parent
    scripts = repo / "common" / "scripts"
    if scripts.is_dir() and str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    import install_provenance_lag_chair_file as iplc  # noqa: WPS433

    return iplc


def file_install_provenance_lag_issue(
    machine: str,
    *,
    product: str,
    behind_n: int,
    threshold: int,
    fingerprint: str,
    driver: str = "",
    sources: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """File or dedupe-comment one machine-pinned install FR (FR #14056)."""
    mid = (machine or "").strip().lower()
    if not mid or mid == "unknown":
        return {"ok": True, "skipped": "invalid_machine", "machine": mid}
    if not file_intake_enabled():
        return {"ok": True, "skipped": "file_disabled", "machine": mid}
    if not intake_cooldown_ok(mid):
        return {"ok": True, "skipped": "cooldown", "machine": mid}
    if sources:
        for src in sources:
            root_s = str(src.get("root") or "")
            if root_s and _is_ephemeral_test_home(Path(root_s)):
                return {
                    "ok": True,
                    "skipped": "ephemeral_install_root",
                    "machine": mid,
                    "root": root_s,
                }
    script = resolve_report_script()
    if script is None:
        return {"ok": False, "error": "Report-BobiverseIntakeIssue.ps1 missing", "machine": mid}
    try:
        iplc = _import_chair_file()
    except Exception as exc:
        return {"ok": False, "error": f"chair_file import: {type(exc).__name__}", "machine": mid}
    root = ""
    if sources:
        for src in sources:
            if str(src.get("product") or "").lower() == product:
                root = str(src.get("root") or "")
                break
    title = iplc.issue_title(machine=mid, product=product, behind_n=behind_n)
    body = iplc.issue_body(
        machine=mid,
        product=product,
        behind_n=behind_n,
        threshold=threshold,
        fingerprint=fingerprint,
        driver=driver,
        root=root,
    )
    cmd = [
        "powershell.exe",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(script),
        "-Repo",
        REPO,
        "-Kind",
        "fr",
        "-Title",
        title,
        "-Body",
        body,
        "-Machine",
        mid,
        "-Agent",
        "install_provenance_lag-monitor",
        "-DedupeKey",
        fingerprint,
    ]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=90, check=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}", "machine": mid}
    out = ((p.stdout or "") + "\n" + (p.stderr or "")).strip()
    ok = p.returncode == 0
    if ok:
        mark_intake_filed(mid, out[-200:])
    return {"ok": ok, "exit_code": p.returncode, "output_tail": out[-400:], "machine": mid}


def _primary_product(sources: list[dict[str, Any]]) -> str:
    for src in sources:
        if str(src.get("product") or "").lower() == "bob":
            return "bob"
    for src in sources:
        p = str(src.get("product") or "").strip().lower()
        if p:
            return p
    return "bob"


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
        git_repo = resolve_bobiverse_git_repo()
        mb = monitor_tree_behind(root, git_repo)
        if mb is not None:
            out["monitor_behind"] = mb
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
        for key in ("worktree_behind", "manifest_behind", "ear_behind", "monitor_behind"):
            val = src.get(key)
            if isinstance(val, int) and val > best:
                best = val
                label = f"{src.get('product')}:{key}"
    return best, label


def evaluate_fixture(
    doc: dict[str, Any],
    machine: str,
    threshold: int,
    args: Any = None,
) -> tuple[dict[str, Any], int]:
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
        filing: dict[str, Any] = {}
        dry = bool(getattr(args, "dry_run", False)) if args is not None else False
        if not dry:
            filing = file_install_provenance_lag_issue(
                fix_mid,
                product="bob",
                behind_n=behind_n,
                threshold=thr,
                fingerprint=fp,
                driver="fixture",
                sources=[{"product": "bob", "root": ""}],
            )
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
                "filing": filing,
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
        return evaluate_fixture(doc, machine, threshold, args)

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

    eph_roots = ephemeral_install_roots(bob_root, jeeves_root, bob=bob, jeeves=jeeves)
    if eph_roots and not allow_ephemeral_install_check():
        return (
            {
                "ok": True,
                "soft_ok": True,
                "reason": "ephemeral_install_root",
                "fr": 10551,
                "machine": machine,
                "install_roots": eph_roots,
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
                filing: dict[str, Any] = {}
                if not getattr(args, "dry_run", False):
                    filing = file_install_provenance_lag_issue(
                        machine,
                        product="bob",
                        behind_n=max(
                            int(sources[0].get("manifest_behind") or 0) if sources else 0,
                            int(sources[0].get("ear_behind") or 0) if sources else 0,
                            1,
                        ),
                        threshold=threshold,
                        fingerprint=fp_drift,
                        driver="bob:manifest_ear_drift",
                        sources=sources,
                    )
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
                        "filing": filing,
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
    monitor_stale = any(
        isinstance(s.get("monitor_behind"), int) and int(s["monitor_behind"]) >= 1
        for s in sources
    )
    if monitor_stale:
        behind_n = max(behind_n, threshold + 1)
        driver = driver or "jeeves:monitor_behind"
    measurable = any(
        k in s
        for s in sources
        for k in ("worktree_behind", "manifest_behind", "ear_behind", "monitor_behind")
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
        filing: dict[str, Any] = {}
        if not getattr(args, "dry_run", False):
            filing = file_install_provenance_lag_issue(
                machine,
                product=_primary_product(sources),
                behind_n=behind_n,
                threshold=threshold,
                fingerprint=fp,
                driver=driver,
                sources=sources,
            )
            if filing.get("ok") is False and filing.get("error"):
                findings.append(f"intake file failed: {filing.get('error')}")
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
                "filing": filing,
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