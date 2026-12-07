"""FR #14056: machine-pin install provenance lag install FRs at file/reopen.

When ``install_provenance_lag`` files or reopens a via-intake install FR, chair must
same-turn stamp ``needs-<machine>`` (GitHub + queue row) and ``require_machine=<machine>``.
Class of #12193 offered to Cursor seats without a pin.
"""
from __future__ import annotations

import re
from typing import Any, Callable

REPO = "SimonBarnett/bobiverse"
MARKER = "<!-- bob_fr14056_install_provenance_lag_chair -->"
_FP_RE = re.compile(r"install_sha_behind_tip:([a-z0-9_.-]+):\d+", re.I)
_DRIFT_FP_RE = re.compile(r"install_manifest_ear_drift:([a-z0-9_.-]+)", re.I)
_TITLE_RE = re.compile(
    r"(?i)\b(?:bob|jeeves)\s+install\s+on\s+([a-z0-9_.-]+)\b",
)
_MACHINE_LINE_RE = re.compile(r"(?i)^Machine\s+([a-z0-9_.-]+)\s*$", re.M)
_PRODUCT_LINE_RE = re.compile(r"(?i)^Product\s+(bob|jeeves)\s*$", re.M)
_BEHIND_RE = re.compile(r"(?i)commits?\s+behind\s+tip|manifest_behind|provenance\s+lag")


def needs_machine_label(machine: str) -> str:
    mid = str(machine or "").strip().lower() or "unknown"
    return f"needs-{mid}"


def _normalize_machine(raw: str) -> str:
    mid = str(raw or "").strip().lower()
    if not mid:
        return ""
    try:
        import bobreport

        folded = str(bobreport.fold_machine_id(mid) or "").strip().lower()
        if folded:
            return folded
        norm = str(bobreport.normalize_machine_id(mid) or "").strip().lower()
        return norm or mid
    except Exception:
        return mid


def is_install_provenance_lag_install_fr(
    *,
    title: str = "",
    body: str = "",
    labels: Any = (),
) -> bool:
    """True for via-intake install tip catch-up receipts from install_provenance_lag."""
    labs = labels or ()
    if isinstance(labs, str):
        labs = [labs]
    labs_l = {str(x).strip().lower() for x in labs}
    blob = f"{title}\n{body}"
    if MARKER.lower() in blob.lower():
        return True
    if _FP_RE.search(blob) or _DRIFT_FP_RE.search(blob):
        return True
    if "install_provenance_lag" in blob.lower() and _BEHIND_RE.search(blob):
        return True
    if _TITLE_RE.search(title or "") and _BEHIND_RE.search(blob):
        return True
    if "via-intake" in labs_l and _TITLE_RE.search(title or "") and "install" in blob.lower():
        return True
    return False


def infer_machine(*, title: str = "", body: str = "") -> str:
    blob = f"{title}\n{body}"
    for rx in (_FP_RE, _DRIFT_FP_RE):
        m = rx.search(blob)
        if m:
            return _normalize_machine(m.group(1))
    m = _TITLE_RE.search(title or "")
    if m:
        return _normalize_machine(m.group(1))
    m = _MACHINE_LINE_RE.search(body or "")
    if m:
        return _normalize_machine(m.group(1))
    return ""


def infer_product(*, body: str = "") -> str:
    m = _PRODUCT_LINE_RE.search(body or "")
    if m:
        return str(m.group(1)).strip().lower()
    blob = (body or "").lower()
    if "product jeeves" in blob or "product: jeeves":
        return "jeeves"
    return "bob"


def issue_title(*, machine: str, product: str, behind_n: int) -> str:
    mid = _normalize_machine(machine) or "unknown"
    prod = (product or "bob").strip().lower()
    n = max(0, int(behind_n))
    title = f"{prod} install on {mid} is {n} commits behind tip"
    return title[:200]


def issue_body(
    *,
    machine: str,
    product: str,
    behind_n: int,
    threshold: int,
    fingerprint: str,
    driver: str = "",
    root: str = "",
    extra: str = "",
) -> str:
    mid = _normalize_machine(machine) or "unknown"
    prod = (product or "bob").strip().lower()
    lines = [
        f"require_machine: {mid}",
        "",
        MARKER,
        "",
        "## What",
        f"install_provenance_lag EXIT 1. {prod} on {mid} is behind origin/main.",
        "",
        "## Where",
        "Check install_provenance_lag (FR #10551). "
        f"Machine {mid}. Product {prod}."
        + (f" Root {root}." if root else ""),
        "",
        "## Evidence",
        f"fingerprint {fingerprint}. behind_n={int(behind_n)} threshold={int(threshold)}"
        + (f" driver={driver}." if driver else "."),
    ]
    if extra:
        lines.append(extra.strip())
    lines.extend(
        [
            "",
            "## Fix",
            f"Fleet install/update of {prod} on {mid} to tip once the install gate allows. "
            "Do not install from a non-target cloud seat.",
            "",
            "_via-intake FR=#14056 install_provenance_lag chair auto-file_",
        ]
    )
    return "\n".join(lines)


def ensure_row_pin(row: dict) -> str:
    """Stamp queue row labels + require_machine for install provenance lag FRs."""
    if not isinstance(row, dict) or str(row.get("task") or "").upper() != "FR":
        return ""
    title = str(row.get("title") or "")
    body = str(row.get("body") or "")
    labs = row.get("labels") or []
    if not is_install_provenance_lag_install_fr(title=title, body=body, labels=labs):
        return ""
    mid = infer_machine(title=title, body=body)
    if not mid:
        return ""
    pin_line = f"require_machine: {mid}"
    if pin_line.lower() not in body.lower():
        body = (body.rstrip() + "\n\n" + pin_line + "\n") if body.strip() else pin_line + "\n"
        row["body"] = body
    if isinstance(labs, str):
        labs = [labs]
    elif not isinstance(labs, list):
        labs = list(labs or [])
    need = needs_machine_label(mid)
    labs_l = {str(x).strip().lower() for x in labs}
    if need.lower() not in labs_l:
        labs.append(need)
    row["labels"] = labs
    row["require_machine"] = mid
    row["require_machine_operator"] = True
    row["install_provenance_lag_pin"] = True
    return mid


def _gh_add_labels(repo: str, number: int, labels: list[str]) -> bool:
    labs = [str(x).strip() for x in labels if str(x).strip()]
    if not labs or number <= 0:
        return False
    try:
        from gh_filer import GitHubFiler, ensure_gh_token_env

        ensure_gh_token_env()
        filer = GitHubFiler()
        filer.ensure_labels(repo, labs)
        import subprocess

        proc = subprocess.run(
            [
                filer.gh_bin,
                "issue",
                "edit",
                str(int(number)),
                "-R",
                repo,
                "--add-label",
                ",".join(labs),
            ],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        return proc.returncode == 0
    except Exception:
        return False


def ensure_github_issue_pin(
    repo: str,
    number: int,
    *,
    title: str = "",
    body: str = "",
    labels: Any = (),
    add_labels: Callable[[int, list[str]], Any] | None = None,
) -> dict[str, Any]:
    """Same-turn GitHub pin: needs-* label + require_machine body line."""
    out: dict[str, Any] = {"ok": False, "machine": "", "number": int(number or 0)}
    if number <= 0:
        out["error"] = "bad number"
        return out
    if not is_install_provenance_lag_install_fr(title=title, body=body, labels=labels):
        out["skipped"] = "not install_provenance_lag class"
        out["ok"] = True
        return out
    mid = infer_machine(title=title, body=body)
    if not mid:
        out["error"] = "no machine"
        return out
    out["machine"] = mid
    need = needs_machine_label(mid)
    pin_line = f"require_machine: {mid}"
    body_s = str(body or "")
    new_body = body_s
    if pin_line.lower() not in body_s.lower():
        new_body = (body_s.rstrip() + "\n\n" + pin_line + "\n") if body_s.strip() else pin_line + "\n"
        if MARKER not in new_body:
            new_body = new_body.rstrip() + "\n\n" + MARKER + "\n"
        try:
            from gh_filer import GitHubFiler

            GitHubFiler().edit_issue_body(repo, int(number), new_body)
            out["body_updated"] = True
        except Exception as exc:
            out["body_error"] = f"{type(exc).__name__}"
    if add_labels is not None:
        try:
            add_labels(int(number), [need])
            out["labels_added"] = True
        except Exception as exc:
            out["label_error"] = f"{type(exc).__name__}"
    else:
        out["labels_added"] = _gh_add_labels(repo, int(number), [need])
    out["ok"] = True
    return out


def maybe_pin_intake_issue(
    filer: Any,
    repo: str,
    number: int,
    *,
    title: str,
    body: str,
    labels: list[str] | None = None,
) -> dict[str, Any] | None:
    """Intake chair hook after file/reopen."""
    if int(number or 0) <= 0:
        return None
    if not is_install_provenance_lag_install_fr(
        title=title, body=body, labels=labels or []
    ):
        return None

    def _add(num: int, labs: list[str]) -> None:
        if hasattr(filer, "ensure_labels"):
            filer.ensure_labels(repo, labs)
        _gh_add_labels(repo, num, labs)

    return ensure_github_issue_pin(
        repo,
        int(number),
        title=title,
        body=body,
        labels=labels or [],
        add_labels=_add,
    )