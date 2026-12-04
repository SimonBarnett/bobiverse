#!/usr/bin/env python3
"""FR #11716: close open ``reap: silent`` watchdog receipts (FR #10487).

These intakes record that the live silent-process watchdog already reaped a wedged
pid on the host. They are audit receipts, not shop implementation work.
``ticket_closure`` calls ``reconcile_open_reap_receipts`` each pass.
"""
from __future__ import annotations

import re
from typing import Any, Callable

REAP_SILENT_REPO = "SimonBarnett/bobiverse"
REAP_SILENT_TITLE_RE = re.compile(r"(?i)^reap:\s*silent\b")
CLOSE_COMMENT = (
    "Receipt only: FR #10487 silent-process watchdog already reaped this pid on the "
    "filing host. No further shop work. Start-Bob / Start-Jeeves NSSM wrappers: "
    "https://github.com/SimonBarnett/bobiverse/pull/11989 and "
    "https://github.com/SimonBarnett/bobiverse/pull/11994. Stale in-process reaper "
    "after sync recompile: tray ForceNew on sync (FR #12017 / #12045). On-disk bob-tray.exe "
    "newer than the live tray: ForceNew on sync (FR #12057). "
    "Long sync wait: Start-Bob heartbeat during out-of-process sync (FR #12057). "
    "Shop seat reload of silent_process_watchdog + sync Start-Bob stamp ForceNew (FR #12062). "
    "Script-only watchdog pull without dialog recompile: tray ForceNew on sync (FR #12061). "
    "Live tray older than on-disk watchdog pins without bob-tray.exe change: ForceNew on sync (FR #12069). "
    "Pre-sync ForceNew from Start-Bob before out-of-process sync (FR #12072; flamingo pid 47640 class FR #12060). "
    "Pre-sync ForceNew even when no-update suppresses sync (FR #12091, FR #12106). "
    "In-memory reaper when SilentProcessReaper.cs is newer than bob-tray.exe: ForceNew (FR #12091, FR #12106). "
    "Pre-sync dots newest BobTrayLifecycle (repo work tree when tools lag): FR #12109, FR #12107. "
    "Pre-sync lifecycle via Get-BobTrayLifecycleDotSourcePath (FR #12104). "
    "Pre-sync ForceNew settle wait + heartbeat while old tray exits (FR #12122). "
    "Settle until stale bob-tray gone, not only new tray born (FR #12126 pid 47472; FR #12130; receipt #12115 flamingo). "
    "Pre-sync pin-stale settle when ForceNew skipped but tray predates watchdog pins (FR #12136). "
    "Pin BobTrayLifecycle/Bobiverse-Common mtimes in tray ForceNew (FR #12144). "
    "Pre-sync settle on any live tray (not only ForceNew) + NSSM safe-pulse when stale trays with seats remain "
    "(FR #12146). "
    "Live tray with successful pre-sync settle still risks reap until sync heartbeat: short NSSM safe-pulse "
    "(FR #12506 pid 27692, FR #12647 pid 19020, FR #12655 pid 44820 flamingo). "
    "(FR #12506 pid 27692, FR #12647 pid 19020 flamingo). "
    "(FR #12506 pid 27692 flamingo). "
    "(FR #12146; flamingo pid 5152 class FR #12368). "
    "NSSM safe-pulse when a live tray skipped ForceNew but may still host a stale in-memory reaper (FR #12155). "
    "NSSM safe-pulse on every pre-sync while any bob-tray is present, including after ForceNew (FR #12323). "
    "NSSM safe-pulse when a live tray skipped ForceNew but may still host a stale in-memory reaper (FR #12168, FR #12228). "
    "Tray SilentProcessReaper resident_waiter parity with Python watchdog (agent ps-script hosts): FR #12250. "
    "Flamingo idle Start-Bob reap before tray resident_waiter loaded (FR #12238 pid 30176). "
    "Marchhare ps-script host reaped before that tray fix loaded (FR #12236 pid 17992). "
    "Sync must recompile bob-tray.exe before FR #12061 ForceNew when SilentProcessReaper.cs "
    "changes without a newer bob-tray.exe (FR #12303 pid 20648 marchhare). "
    "Marchhare ps-script host reaped before that sync recompile loaded on the host "
    "(FR #12324 pid 16628 marchhare). "
    "Same class on marchhare before the host loaded that build (FR #12322 pid 15080). "
    "Flamingo D:\\Temp agent-host ps-script host reaped before resident_waiter "
    "parity was live on the host (FR #12507 pid 45264 flamingo). "
    "Flamingo Start-Bob reaped before FR #12146 pre-sync settle/safe-pulse loaded on host "
    "(FR #12510 pid 43240). "
    "Same class on flamingo before that build loaded (FR #12562 pid 45124). "
    "Same class on flamingo before that build loaded (FR #12569 pid 5008). "
    "Same class on flamingo before that build loaded (FR #12648 pid 47072). "
    "Flamingo D:\\Temp agent-host ps-script host reaped before resident_waiter "
    "parity was live on the host (FR #12643 pid 35012 flamingo). "
    "Roslyn VBCSCompiler ``dotnet exec`` server: spare idle compiler host (FR #12597). "
    "Flamingo cloud shop seat ``cloud-worktrees`` workspace (receipt #12654 pid 45992): "
    "FR #12654. "
    "Flamingo ``D:\\Temp`` Cursor agent ``ps-script`` tool shell without workspace in "
    "cmdline (receipt #12663 pid 44400 flamingo-cloud2): resident_waiter spares on main; "
    "reaped when stale in-memory tray reaper lacked loaded parity (same class as FR #12507). "
    "FR #12663. "
    "Flamingo Start-Bob reaped before FR #12146 pre-sync settle/safe-pulse loaded on host "
    "(FR #12670 pid 30740; same class as FR #12569 pid 5008). "
    "Flamingo NSSM Start-Bob reaped before pre-sync settle/safe-pulse build was live "
    "(FR #12684 pid 17872; class FR #12146). "
    "Same class on flamingo before that build loaded (FR #12694 pid 12720). "
    "Same class on flamingo before that build loaded (FR #12710 pid 4508). "
    "Same class on flamingo before that build loaded (FR #12712 pid 31460). "
    "Same class on flamingo before that build loaded (FR #12734 pid 37580). "
    "Same class on flamingo before that build loaded (FR #12728 pid 26340). "
    "Flamingo ``D:\\Temp`` Cursor cloud seat ``ps-script`` tool shell (receipt #12713 pid 31368 "
    "flamingo-cloud2): resident_waiter spares on main; reaped when stale in-memory tray reaper "
    "lacked loaded parity (same class as FR #12663). "
    "FR #12713. "
    "Same class on flamingo-cloud1 before that build loaded (FR #12735 pid 29264). "
    "FR #12735. "
    "Same class on flamingo-cloud1 before that build loaded (FR #12750 pid 21468). "
    "FR #12750. "
    "Same class on flamingo before that build loaded (FR #12741 pid 29044). "
    "FR #12741. "
    "Same class on flamingo before that build loaded (FR #12751 pid 42916). "
    "FR #12751. "
    "Same class on flamingo before that build loaded (FR #12752 pid 29196). "
    "FR #12752. "
    "Same class on flamingo before that build loaded (FR #12715 pid 25524). "
    "FR #12715. "
    "Same class on flamingo before that build loaded (FR #12789 pid 50892). "
    "FR #12789. "
    "Same class on flamingo before that build loaded (FR #12791 pid 46496). "
    "FR #12791. "
    "Same class on flamingo before that build loaded (FR #12787 pid 41532). "
    "FR #12787. "
    "Same class on flamingo before that build loaded (FR #12799 pid 35464). "
    "FR #12799. "
    "Same class on flamingo before that build loaded (FR #13037 pid 24012). "
    "FR #13037. "
    "Marchhare ps-script host reaped before resident_waiter parity was live on the "
    "host (receipt #12843 pid 26160; same class as FR #12324). "
    "FR #12843. "
    "Same class on flamingo before that build loaded (FR #13044 pid 23428). "
    "FR #13044. "
    "Same class on flamingo before that build loaded (FR #12840 pid 512). "
    "FR #12840. "
    "Same class on flamingo before that build loaded (FR #12836 pid 34488). "
    "FR #12836. "
    "Same class on flamingo before that build loaded (FR #12749 pid 38376). "
    "FR #12749. "
    "Flamingo ``D:\\Temp`` Cursor agent ``ps-script`` tool shell (receipt #12798 pid 43564): "
    "resident_waiter spares on main; reaped when stale in-memory tray reaper lacked loaded parity "
    "(same class as FR #12713). FR #12798. "
    "Same class on flamingo before that build loaded (FR #12747 pid 26852). "
    "FR #12747. "
    "Same class on flamingo-cloud1 before the host loaded that build (receipt #12727 pid 29844). "
    "FR #12727. "
    "Same class on flamingo before that build loaded (FR #12662 pid 37220). "
    "Same class on flamingo before that build loaded (FR #12697 pid 47860). "
    "Same class on flamingo before that build loaded (FR #12691 pid 13644). "
    "Same class on flamingo before that build loaded (FR #12688 pid 35312). "
    "Flamingo ``D:\\Temp`` Cursor agent ``ps-script`` tool shell without workspace in "
    "cmdline (receipt #12683 pid 41356 flamingo-cloud2): same class as FR #12663. "
    "FR #12683. "
    "Flamingo ``D:\\\\Temp`` Cursor cloud shop seat ``ps-script`` tool shell "
    "(receipt #12672 pid 32068 flamingo-cloud1): resident_waiter spares on main; "
    "reaped when stale in-memory tray reaper lacked loaded parity (same class as FR #12663). "
    "FR #12672. "
    "Flamingo D:\\Temp agent-host ps-script host reaped before resident_waiter "
    "parity was live on the host (FR #12660 pid 35264 flamingo). "
    "Same D:\\\\Temp agent-host ps-script class on flamingo before resident_waiter "
    "parity was live on the host (FR #12651 pid 35260). "
    "Same class on flamingo before that build loaded (FR #12478 pid 15008). "
    "Flamingo Start-Bob reaped while waiting on bob-ear or FR #10558 backoff with no stdout redirect "
    "(receipt #12673 pid 29604): pulse during backoff and ear child wait (FR #12673). "
    "Start-Bob pre-sync ForceNew without recompile (FR #12333 pid 50184 flamingo): "
    "Invoke-BobTrayRecompileSilentReaperIfBehindBinary in BobTrayLifecycle.ps1. "
    "NSSM safe-pulse when a live tray skipped ForceNew but may still host a stale in-memory reaper (FR #12155, FR #12168). "
    "Pre-sync pin-stale settle (FR #12153 pid 51320 flamingo). "
    "Watchdog base: https://github.com/SimonBarnett/bobiverse/pull/11676"
)

CloseIssue = Callable[[str, int, str], None]
ListOpenIssues = Callable[[str], list[dict[str, Any]]]


def _is_reap_receipt(issue: dict[str, Any]) -> bool:
    title = str(issue.get("title") or "").strip()
    return bool(REAP_SILENT_TITLE_RE.match(title))


def maybe_close_reap_receipt(
    issue: dict[str, Any],
    *,
    close_issue: CloseIssue,
) -> dict[str, Any]:
    """Close one open reap receipt; no-op when not open / not a reap receipt."""
    import intake_receipt_roll

    title = str(issue.get("title") or "").strip()
    if intake_receipt_roll.receipt_class_for_title(title) == "reap_silent":
        return {
            "number": issue.get("number"),
            "action": "skipped_receipt_keeper",
        }
    if not _is_reap_receipt(issue):
        return {"number": issue.get("number"), "action": "skipped_not_reap"}
    st = str(issue.get("state") or "open").strip().lower()
    if st not in ("open", "opened"):
        return {"number": issue.get("number"), "action": "skipped_not_open"}
    try:
        num = int(issue.get("number"))
    except (TypeError, ValueError):
        return {"number": issue.get("number"), "action": "skipped_bad_number"}
    if num < 1:
        return {"number": num, "action": "skipped_bad_number"}
    close_issue(REAP_SILENT_REPO, num, CLOSE_COMMENT)
    return {"number": num, "action": "closed"}


def default_list_open_reap_issues(repo: str) -> list[dict[str, Any]]:
    import fr_digest_auto_close as fac

    return [i for i in fac.default_list_open_issues(repo) if _is_reap_receipt(i)]


def default_close_issue(repo: str, number: int, comment: str) -> None:
    import fr_digest_auto_close as fac

    fac.default_close_issue(repo, int(number), comment)


def reconcile_open_reap_receipts(
    *,
    list_open: ListOpenIssues = default_list_open_reap_issues,
    close_issue: CloseIssue = default_close_issue,
) -> list[dict[str, Any]]:
    """Walk open reap receipts and close them (never raises)."""
    try:
        issues = list_open(REAP_SILENT_REPO)
    except Exception as exc:  # noqa: BLE001
        return [{"action": "error", "reason": f"list:{type(exc).__name__}"}]
    out: list[dict[str, Any]] = []
    for issue in issues:
        try:
            out.append(maybe_close_reap_receipt(issue, close_issue=close_issue))
        except Exception as exc:  # noqa: BLE001
            out.append(
                {
                    "number": issue.get("number"),
                    "action": "error",
                    "reason": type(exc).__name__,
                }
            )
    return out