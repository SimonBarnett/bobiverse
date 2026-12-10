"""FR #14270: detect merge previews that drop harvest gates still on main.

Harvest tips from a stale base can replace ``Invoke-BobiverseHarvest.ps1`` or
``intake.py`` with an older snapshot and silently remove parallel ``Test-Harvest*``
gates and ``harvest-priority-skills`` routing. Compare a three-way merge preview
(``git merge-tree --write-tree``) against symbols and routing needles on
``base_ref`` (default ``origin/main``) for guarded paths only when the PR touches
them.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

DEFAULT_BASE_REF = "origin/main"

# Paths where a stale harvest tip must not regress main-side harvest gates.
MERGE_PREVIEW_GUARD_PATHS = frozenset(
    {
        "common/scripts/Invoke-BobiverseHarvest.ps1",
        "common/scripts/intake.py",
    }
)

PS1_TEST_HARVEST_FN = re.compile(r"(?m)^function\s+(Test-Harvest[A-Za-z0-9_-]+)\b")

# Stable routing stamps (FR #13789); checked as substrings in intake.py on main.
INTAKE_ROUTING_NEEDLES: tuple[str, ...] = (
    'if re.search(r"(?i)harvest-priority-skills", low):',
    '"harvest-priority-skills": "SimonBarnett/priority-mcp"',
    '"harvest-priority-skills": ".grok/skills/harvest-priority-skills/SKILL.md"',
)


def _norm_path(path: str) -> str:
    return str(path or "").strip().replace("\\", "/").lstrip("/")


def _run_git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def merge_base_oid(root: Path, base_ref: str, head_ref: str) -> str:
    proc = _run_git(root, "merge-base", base_ref, head_ref)
    if proc.returncode != 0 or not (proc.stdout or "").strip():
        raise RuntimeError(
            f"git merge-base {base_ref} {head_ref} failed: {proc.stderr or proc.stdout}"
        )
    return proc.stdout.strip()


def merge_preview_tree(root: Path, base_ref: str, head_ref: str) -> str:
    mb = merge_base_oid(root, base_ref, head_ref)
    proc = _run_git(
        root,
        "merge-tree",
        "--write-tree",
        f"--merge-base={mb}",
        base_ref,
        head_ref,
    )
    combined = "\n".join((proc.stdout or "", proc.stderr or ""))
    for line in combined.splitlines():
        candidate = line.strip()
        if re.fullmatch(r"[0-9a-f]{40}", candidate):
            return candidate
    raise RuntimeError(
        f"git merge-tree --write-tree produced no tree oid: {combined.strip()}"
    )


def changed_paths(root: Path, base_ref: str, head_ref: str) -> list[str]:
    proc = _run_git(root, "diff", "--name-only", f"{base_ref}...{head_ref}")
    if proc.returncode != 0:
        raise RuntimeError(
            f"git diff --name-only {base_ref}...{head_ref} failed: {proc.stderr or proc.stdout}"
        )
    return sorted({_norm_path(p) for p in (proc.stdout or "").splitlines() if _norm_path(p)})


def read_blob(root: Path, ref: str, path: str) -> str:
    proc = _run_git(root, "show", f"{ref}:{path}")
    if proc.returncode != 0:
        return ""
    return proc.stdout or ""


def test_harvest_functions_in_ps1(text: str) -> list[str]:
    return sorted(set(PS1_TEST_HARVEST_FN.findall(text or "")))


def missing_test_harvest_functions(main_text: str, merge_text: str) -> list[str]:
    merge = merge_text or ""
    missing: list[str] = []
    for name in test_harvest_functions_in_ps1(main_text):
        if not re.search(rf"(?m)^function\s+{re.escape(name)}\b", merge):
            missing.append(name)
    return missing


def missing_intake_needles(main_text: str, other_text: str) -> list[str]:
    other = other_text or ""
    return [n for n in INTAKE_ROUTING_NEEDLES if n in (main_text or "") and n not in other]


def merge_preview_has_conflicts(text: str) -> bool:
    return bool(
        re.search(
            r"^<<<<<<< ",
            text or "",
            re.M,
        )
    )


def violations_for_paths(
    root: Path,
    *,
    base_ref: str,
    head_ref: str,
    tree_oid: str,
    paths: list[str],
) -> list[str]:
    errs: list[str] = []
    for path in paths:
        norm = _norm_path(path)
        if norm not in MERGE_PREVIEW_GUARD_PATHS:
            continue
        main_text = read_blob(root, base_ref, norm)
        head_text = read_blob(root, head_ref, norm)
        merge_text = read_blob(root, tree_oid, norm)
        if not main_text.strip():
            continue
        if merge_preview_has_conflicts(merge_text):
            errs.append(f"{norm}: merge preview has unresolved conflict markers")
        if norm.endswith(".ps1"):
            for fn in missing_test_harvest_functions(main_text, head_text):
                errs.append(
                    f"{norm}: PR tip drops {fn} still present on {base_ref} (stale base?)"
                )
            for fn in missing_test_harvest_functions(main_text, merge_text):
                errs.append(f"{norm}: merge preview drops {fn} (still on {base_ref})")
            for fn in missing_test_harvest_functions(head_text, merge_text):
                errs.append(f"{norm}: merge preview drops {fn} (present on PR tip)")
        if norm == "common/scripts/intake.py":
            for needle in missing_intake_needles(main_text, head_text):
                short = needle if len(needle) < 72 else needle[:69] + "..."
                errs.append(f"{norm}: PR tip drops routing needle: {short}")
            for needle in missing_intake_needles(main_text, merge_text):
                short = needle if len(needle) < 72 else needle[:69] + "..."
                errs.append(f"{norm}: merge preview drops routing needle: {short}")
    return errs


def check_merge_preview(
    root: Path,
    *,
    base_ref: str = DEFAULT_BASE_REF,
    head_ref: str = "HEAD",
) -> list[str]:
    touched = changed_paths(root, base_ref, head_ref)
    guard_touched = [p for p in touched if p in MERGE_PREVIEW_GUARD_PATHS]
    if not guard_touched:
        return []
    tree = merge_preview_tree(root, base_ref, head_ref)
    seen: set[str] = set()
    out: list[str] = []
    for line in violations_for_paths(
        root, base_ref=base_ref, head_ref=head_ref, tree_oid=tree, paths=guard_touched
    ):
        if line not in seen:
            seen.add(line)
            out.append(line)
    return out