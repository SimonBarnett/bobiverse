"""FR #14025: operator playbook when fleet install ``git fetch`` is blocked.

Delegates detection and clone paths to ``repo_clone_store`` (FR #13581 / #13752).
"""
from __future__ import annotations

import os
import sys

_REPO_SCRIPTS = os.path.dirname(os.path.abspath(__file__))
if _REPO_SCRIPTS not in sys.path:
    sys.path.insert(0, _REPO_SCRIPTS)

import repo_clone_store as rcs  # noqa: E402


def is_install_fetch_permission_denied(stderr_or_message: str) -> bool:
    """True when fetch stderr matches install metadata contention."""
    return rcs.install_fetch_metadata_contention(stderr_or_message)


def suggest_job_bare_clone_path(job_worktree_base: str, repo: str) -> str:
    """``<base>/<leaf>/<leaf>.git`` (FR #13752 bare mirror path)."""
    leaf = rcs.repo_leaf(repo)
    paths = rcs.job_worktree_bare_clone_paths(
        {"BOB_JOB_WORKTREE_BASE": (job_worktree_base or "").strip()},
        leaf,
    )
    return paths[0] if paths else ""


def suggest_job_repo_clone_store(job_worktree_base: str, repo: str) -> str:
    """``<base>/_repo-clones/<leaf>`` full clone store (FR #13581)."""
    return rcs.job_worktree_clone_store(
        rcs.repo_leaf(repo),
        {"BOB_JOB_WORKTREE_BASE": (job_worktree_base or "").strip()},
    )


def seat_clone_playbook_lines(install_root: str, job_worktree_base: str) -> list[str]:
    install = (install_root or r"<ai root>\bob").strip()
    base = (job_worktree_base or r"<data drive>\ai\worktrees").strip()
    bare = suggest_job_bare_clone_path(base, "SimonBarnett/bobiverse")
    store = suggest_job_repo_clone_store(base, "SimonBarnett/bobiverse")
    return [
        f"FR #14025: install fetch blocked at {install} (ircBob/SYSTEM holds .git).",
        f"1. Set BOB_JOB_WORKTREE_BASE={base} (roomy fixed disk; never a drive root).",
        f"2. Prefer bare mirror: git clone --bare https://github.com/SimonBarnett/bobiverse.git {bare}",
        f"   Or full store: gh repo clone SimonBarnett/bobiverse {store}",
        "3. Set BOB_REPO_CLONE_bobiverse to the bare or full clone path.",
        "   Legacy operator mirror (FR #14038): "
        r"D:\ai\agentic_irc\worktrees\bobiverse\bobiverse-clone "
        "is auto-resolved when present (cloud MRB/FR fetches).",
        "4. git -C <clone> fetch origin main (MRB: refs/pull/<n>/head); git worktree add from <clone>.",
        "Never git fetch -C the install sparse tree while ircBob is Running.",
        "5. FR #14139 API fallback when git push cannot write refs/heads (install .git locked):",
        "   gh api repos/SimonBarnett/bobiverse/git/refs -f ref=refs/heads/fr-N -f sha=<commit_sha>",
        "   (PATCH refs/heads/<branch> when the branch already exists). Land PR via gh pr create as usual.",
        "See: python common/scripts/job_install_clone_playbook.py",
    ]


def main() -> int:
    import argparse

    p = argparse.ArgumentParser(description="FR #14025 install-locked fetch playbook")
    p.add_argument("--install-root", default=r"C:\ai\bob")
    p.add_argument("--job-base", default=r"D:\ai\worktrees")
    p.add_argument("--check-text", default="", help="Git stderr; exits 1 when locked-fetch pattern matches")
    args = p.parse_args()
    if args.check_text:
        return 0 if not is_install_fetch_permission_denied(args.check_text) else 1
    for line in seat_clone_playbook_lines(args.install_root, args.job_base):
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())