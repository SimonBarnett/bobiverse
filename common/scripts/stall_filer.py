"""FR #5164: file one deduped bobiverse issue per stall fingerprint.

Never raises. Token-less / 403 / rate-limit -> local spool. Rate window per
fingerprint plus a global issues-per-hour cap.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any, Callable

import crash_report
import stall_detectors as _sd

REPO = "SimonBarnett/bobiverse"
SELF_REVIEW_STALL_TITLE = "stall:self-review-deadlock:"
HEALED_SELF_REVIEW_COMMENT = (
    "Chair stall-scan: self-review deadlock cleared (FR #9343); "
    "detector silent after heal / merged waiting tips."
)
# FR #14142: monitor idle_seats intake receipts (non-chair repeat filing).
MONITOR_IDLE_OPEN_WORK_TITLE = "monitor idle_seats: idle_with_open_work"
IDLE_WITH_OPEN_WORK_FP = "idle_with_open_work"
HEALED_IDLE_WITH_OPEN_COMMENT = (
    "Chair idle_seats: idle_with_open_work cleared (FR #14142); "
    "detector silent after heal — no repeat monitor intake."
)
# FR #14256: monitor health intake on non-chair hosts (local services missing).
MONITOR_NON_CHAIR_HEALTH_TITLE = "monitor health:"
NON_CHAIR_HEALTH_FP = "non_chair_health:local_services_missing"
HEALED_NON_CHAIR_HEALTH_COMMENT = (
    "Chair health: non-chair local services cleared (FR #14256); "
    "monitor soft-pass via live /report — no repeat intake."
)
STATE_NAME = "stall-filer.json"
SPOOL_NAME = "stall-spool.jsonl"
FP_COOLDOWN_S = 6 * 3600
COMMENT_S = 30 * 60
GLOBAL_PER_HOUR = 4
FP_MARKER = "<!-- stall-fp:{fp} -->"


def state_path(home: Path) -> Path:
    return Path(home) / STATE_NAME


def spool_path(home: Path) -> Path:
    return Path(home) / SPOOL_NAME


def load_state(home: Path) -> dict[str, Any]:
    p = state_path(home)
    if not p.is_file():
        return {"fps": {}, "hour": 0, "hour_count": 0}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {"fps": {}, "hour": 0, "hour_count": 0}
    except Exception:
        return {"fps": {}, "hour": 0, "hour_count": 0}


def save_state(home: Path, state: dict[str, Any]) -> None:
    state_path(home).write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def _hour_bucket(now: float) -> int:
    return int(now // 3600)


def _dedupe_key(fp: str) -> str:
    return hashlib.sha256(fp.encode("utf-8")).hexdigest()[:32]


def issue_body(finding: dict[str, Any], *, excerpt: str = "") -> str:
    fp = str(finding.get("fingerprint") or "")
    ev = finding.get("evidence") if isinstance(finding.get("evidence"), dict) else {}
    nick = str((ev or {}).get("nick") or "").strip()
    machine = str((ev or {}).get("machine") or "").strip()
    redacted = crash_report.redact(json.dumps(ev or {}, indent=2)[:4000])
    log_bit = crash_report.redact((excerpt or "")[-2000:])
    # FR #6195: stable machine + volatile nick in the header (not only JSON evidence).
    ident = (
        f"fingerprint=`{fp}`\n"
        f"detector=`{finding.get('id')}` key=`{finding.get('key')}`\n"
    )
    if machine:
        ident += f"machine=`{machine}`\n"
    if nick:
        ident += f"nick=`{nick}`\n"
    return (
        f"{FP_MARKER.format(fp=fp)}\n"
        f"{ident}\n"
        f"## Evidence\n```json\n{redacted}\n```\n"
        f"## Log excerpt\n```\n{log_bit}\n```\n"
        f"\n---\n_via-intake FR=#5164 stall detector_\n"
    )


def apply_findings(
    findings: list[dict[str, Any]],
    *,
    home: Path,
    now: float | None = None,
    excerpt: str = "",
    list_open: Callable[[str], list[dict[str, Any]]] | None = None,
    comment: Callable[[int, str], Any] | None = None,
    create: Callable[[str, str], Any] | None = None,
    cooldown_s: float = FP_COOLDOWN_S,
    comment_s: float = COMMENT_S,
    global_per_hour: int = GLOBAL_PER_HOUR,
) -> list[dict[str, Any]]:
    """Process findings. Returns action records. Never raises."""
    actions: list[dict[str, Any]] = []
    try:
        now_f = time.time() if now is None else float(now)
        state = load_state(home)
        hour = _hour_bucket(now_f)
        if int(state.get("hour") or 0) != hour:
            state["hour"] = hour
            state["hour_count"] = 0
        fps = state.setdefault("fps", {})
        if not isinstance(fps, dict):
            fps = {}
            state["fps"] = fps

        for finding in findings or []:
            fp = str(finding.get("fingerprint") or "")
            if not fp:
                continue
            prev = fps.get(fp) if isinstance(fps.get(fp), dict) else {}
            last_at = float(prev.get("last_at") or 0)
            last_c = float(prev.get("last_comment_at") or 0)
            issue_n = prev.get("issue")

            twin = None
            if list_open is not None:
                try:
                    for iss in list_open(fp) or []:
                        if iss:
                            twin = iss
                            break
                except Exception as exc:  # noqa: BLE001
                    actions.append({"fp": fp, "action": "list_error", "error": type(exc).__name__})

            if twin and comment is not None:
                if last_c and (now_f - last_c) < comment_s:
                    actions.append({"fp": fp, "action": "deduped", "issue": twin.get("number")})
                    continue
                try:
                    comment(int(twin.get("number")), issue_body(finding, excerpt=excerpt)[:4000])
                    fps[fp] = {
                        "last_at": last_at or now_f,
                        "last_comment_at": now_f,
                        "issue": int(twin.get("number")),
                    }
                    actions.append({"fp": fp, "action": "comment", "issue": int(twin["number"])})
                except Exception as exc:  # noqa: BLE001
                    _spool(home, finding, excerpt, why=str(type(exc).__name__))
                    actions.append({"fp": fp, "action": "spool", "error": type(exc).__name__})
                continue

            if last_at and (now_f - last_at) < cooldown_s:
                actions.append({"fp": fp, "action": "cooldown"})
                continue
            if int(state.get("hour_count") or 0) >= global_per_hour:
                actions.append({"fp": fp, "action": "capped"})
                continue

            title = str(finding.get("title") or fp)[:200]
            body = issue_body(finding, excerpt=excerpt)
            if create is None:
                _spool(home, finding, excerpt, why="no_create")
                actions.append({"fp": fp, "action": "spool", "error": "no_create"})
                continue
            try:
                created = create(title, body)
                num = None
                if isinstance(created, dict):
                    num = created.get("number")
                fps[fp] = {"last_at": now_f, "last_comment_at": now_f, "issue": num}
                state["hour_count"] = int(state.get("hour_count") or 0) + 1
                actions.append({"fp": fp, "action": "created", "issue": num})
            except Exception as exc:  # noqa: BLE001
                _spool(home, finding, excerpt, why=str(type(exc).__name__))
                actions.append({"fp": fp, "action": "spool", "error": type(exc).__name__})

        save_state(home, state)
    except Exception as exc:  # noqa: BLE001
        actions.append({"action": "fatal", "error": type(exc).__name__})
    return actions


def _spool(home: Path, finding: dict[str, Any], excerpt: str, *, why: str) -> None:
    line = json.dumps(
        {
            "why": why,
            "finding": finding,
            "excerpt": crash_report.redact(excerpt or "")[:2000],
            "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        },
        ensure_ascii=True,
    )
    p = spool_path(home)
    with p.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def default_create(title: str, body: str) -> dict[str, Any]:
    fp = ""
    for line in body.splitlines():
        if line.startswith("fingerprint="):
            fp = line.split("`", 2)[1] if "`" in line else ""
            break
    sig = _dedupe_key(fp or title)
    return crash_report._post_intake(title, body, repo=REPO, sig=sig, exe="jeeves-stall")


def clear_fingerprint_state(home: Path, fp: str) -> bool:
    """Drop one fingerprint from stall-filer local state (FR #14142). Never raises."""
    key = str(fp or "").strip()
    if not key:
        return False
    try:
        state = load_state(home)
        fps = state.get("fps") if isinstance(state.get("fps"), dict) else {}
        if not isinstance(fps, dict) or key not in fps:
            return False
        del fps[key]
        state["fps"] = fps
        save_state(home, state)
        return True
    except Exception:
        return False


def _monitor_idle_open_work_issue_open(issue: dict[str, Any]) -> bool:
    if not isinstance(issue, dict):
        return False
    state = str(issue.get("state") or "open").strip().lower()
    if state not in ("open", "opened", ""):
        return False
    title = str(issue.get("title") or "")
    if title.startswith(MONITOR_IDLE_OPEN_WORK_TITLE):
        return True
    body = str(issue.get("body") or "")
    if FP_MARKER.format(fp=IDLE_WITH_OPEN_WORK_FP) in body:
        return True
    low = body.lower()
    return IDLE_WITH_OPEN_WORK_FP in low and "ingerprint" in low


def maybe_close_healed_idle_with_open_work_intakes(
    *,
    starve_active: bool,
    home: Path,
    list_open_issues: Callable[[str], list[dict[str, Any]]] | None = None,
    close_issue: Callable[[str, int, str], Any] | None = None,
) -> list[dict[str, Any]]:
    """Close open monitor idle_with_open_work intakes when the detector is silent.

    Never raises. Used from ``idle_seats`` after chair heal (FR #14142).
    """
    actions: list[dict[str, Any]] = []
    try:
        if starve_active or close_issue is None:
            return actions
        targets: dict[int, str] = {}
        state = load_state(home)
        fps = state.get("fps") if isinstance(state.get("fps"), dict) else {}
        ent = (fps or {}).get(IDLE_WITH_OPEN_WORK_FP) if isinstance(fps, dict) else None
        if isinstance(ent, dict):
            try:
                num = int(ent.get("issue") or 0)
            except (TypeError, ValueError):
                num = 0
            if num > 0:
                targets[num] = "stall-filer-state"
        if list_open_issues is not None:
            try:
                for iss in list_open_issues(REPO) or []:
                    if not _monitor_idle_open_work_issue_open(iss):
                        continue
                    try:
                        num = int(iss.get("number") or 0)
                    except (TypeError, ValueError):
                        num = 0
                    if num > 0 and num not in targets:
                        targets[num] = "title-scan"
            except Exception as exc:  # noqa: BLE001
                actions.append({"action": "list_error", "error": type(exc).__name__})
        for num, src in sorted(targets.items()):
            try:
                close_issue(REPO, num, HEALED_IDLE_WITH_OPEN_COMMENT)
                actions.append({"action": "closed", "issue": num, "source": src})
            except Exception as exc:  # noqa: BLE001
                actions.append(
                    {"action": "close_error", "issue": num, "error": type(exc).__name__}
                )
        if any(a.get("action") == "closed" for a in actions):
            clear_fingerprint_state(home, IDLE_WITH_OPEN_WORK_FP)
    except Exception as exc:  # noqa: BLE001
        actions.append({"action": "fatal", "error": type(exc).__name__})
    return actions


def _monitor_non_chair_health_issue_open(issue: dict[str, Any]) -> bool:
    if not isinstance(issue, dict):
        return False
    state = str(issue.get("state") or "open").strip().lower()
    if state not in ("open", "opened", ""):
        return False
    title = str(issue.get("title") or "")
    if title.startswith(MONITOR_NON_CHAIR_HEALTH_TITLE) and "ircJeeves=missing" in title:
        return True
    body = str(issue.get("body") or "")
    if FP_MARKER.format(fp=NON_CHAIR_HEALTH_FP) in body:
        return True
    low = body.lower()
    return NON_CHAIR_HEALTH_FP in low and "ingerprint" in low


def maybe_close_healed_non_chair_health_intakes(
    *,
    finding_active: bool,
    home: Path,
    list_open_issues: Callable[[str], list[dict[str, Any]]] | None = None,
    close_issue: Callable[[str, int, str], Any] | None = None,
) -> list[dict[str, Any]]:
    """Close open monitor non-chair health intakes when health soft-passes (FR #14256)."""
    actions: list[dict[str, Any]] = []
    try:
        if finding_active or close_issue is None:
            return actions
        targets: dict[int, str] = {}
        state = load_state(home)
        fps = state.get("fps") if isinstance(state.get("fps"), dict) else {}
        ent = (fps or {}).get(NON_CHAIR_HEALTH_FP) if isinstance(fps, dict) else None
        if isinstance(ent, dict):
            try:
                num = int(ent.get("issue") or 0)
            except (TypeError, ValueError):
                num = 0
            if num > 0:
                targets[num] = "stall-filer-state"
        if list_open_issues is not None:
            try:
                for iss in list_open_issues(REPO) or []:
                    if not _monitor_non_chair_health_issue_open(iss):
                        continue
                    try:
                        num = int(iss.get("number") or 0)
                    except (TypeError, ValueError):
                        num = 0
                    if num > 0 and num not in targets:
                        targets[num] = "title-scan"
            except Exception as exc:  # noqa: BLE001
                actions.append({"action": "list_error", "error": type(exc).__name__})
        for num, src in sorted(targets.items()):
            try:
                close_issue(REPO, num, HEALED_NON_CHAIR_HEALTH_COMMENT)
                actions.append({"action": "closed", "issue": num, "source": src})
            except Exception as exc:  # noqa: BLE001
                actions.append(
                    {"action": "close_error", "issue": num, "error": type(exc).__name__}
                )
        if any(a.get("action") == "closed" for a in actions):
            clear_fingerprint_state(home, NON_CHAIR_HEALTH_FP)
    except Exception as exc:  # noqa: BLE001
        actions.append({"action": "fatal", "error": type(exc).__name__})
    return actions


def _self_review_stall_open(issue: dict[str, Any]) -> bool:
    if not isinstance(issue, dict):
        return False
    title = str(issue.get("title") or "")
    if not title.startswith(SELF_REVIEW_STALL_TITLE):
        return False
    state = str(issue.get("state") or "open").strip().lower()
    return state in ("open", "opened", "")


def maybe_close_healed_self_review_stalls(
    findings: list[dict[str, Any]],
    *,
    home: Path,
    list_open_issues: Callable[[str], list[dict[str, Any]]] | None = None,
    close_issue: Callable[[str, int, str], Any] | None = None,
) -> list[dict[str, Any]]:
    """Close open stall:self-review-deadlock receipts when the detector is silent.

    Never raises. Skips when ``detect_self_review_deadlock`` would still fire.
    """
    actions: list[dict[str, Any]] = []
    try:
        if any(str(f.get("id") or "") == _sd.SELF_REVIEW_ID for f in findings or []):
            return actions
        if close_issue is None:
            return actions
        targets: dict[int, str] = {}
        state = load_state(home)
        fps = state.get("fps") if isinstance(state.get("fps"), dict) else {}
        for fp, ent in (fps or {}).items():
            if not str(fp).startswith(f"stall:{_sd.SELF_REVIEW_ID}:"):
                continue
            if not isinstance(ent, dict):
                continue
            try:
                num = int(ent.get("issue") or 0)
            except (TypeError, ValueError):
                num = 0
            if num > 0:
                targets[num] = "stall-filer-state"
        if list_open_issues is not None:
            try:
                for iss in list_open_issues(REPO) or []:
                    if not _self_review_stall_open(iss):
                        continue
                    try:
                        num = int(iss.get("number") or 0)
                    except (TypeError, ValueError):
                        num = 0
                    if num > 0 and num not in targets:
                        targets[num] = "title-scan"
            except Exception as exc:  # noqa: BLE001
                actions.append({"action": "list_error", "error": type(exc).__name__})
        for num, src in sorted(targets.items()):
            try:
                close_issue(REPO, num, HEALED_SELF_REVIEW_COMMENT)
                actions.append({"action": "closed", "issue": num, "source": src})
            except Exception as exc:  # noqa: BLE001
                actions.append(
                    {"action": "close_error", "issue": num, "error": type(exc).__name__}
                )
        if actions:
            save_state(home, state)
    except Exception as exc:  # noqa: BLE001
        actions.append({"action": "fatal", "error": type(exc).__name__})
    return actions
