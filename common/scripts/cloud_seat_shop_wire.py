"""FR #14438: cloud MEF seat writes :cloud: monitoring and DONE/NACK terminal to outbox."""
from __future__ import annotations

import re
from pathlib import Path

from ear_cloud_workers import (
    _STATUS_DONE,
    _STATUS_FAIL,
    append_seat_outbox,
    done_line,
    feedback_texts,
    nack_line,
)

_GITHUB_PULL = re.compile(
    r"^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/pull/\d+$",
    re.IGNORECASE,
)


def valid_pull_url(url: str) -> bool:
    return bool(_GITHUB_PULL.match((url or "").strip()))


def nack_reason(status: str, pr_url: str) -> str:
    st = (status or "").strip().upper()
    if st in _STATUS_DONE and not valid_pull_url(pr_url):
        return "cloud_finished_without_pull_url"
    if st == "ERROR":
        return "cloud_error"
    if st in ("CANCELLED", "CANCELED"):
        return "cloud_cancelled"
    if st == "FAILED" or st in _STATUS_FAIL:
        return "cloud_failed"
    return "cloud_error"


def terminal_wire(task: str, repo: str, num: str, status: str, pr_url: str = "") -> str | None:
    """One terminal shop line for a cloud agent run, or None when status is not terminal."""
    st = (status or "").strip().upper()
    if st in _STATUS_DONE and valid_pull_url(pr_url):
        return done_line(task, repo, num, pr_url.strip())
    if st in _STATUS_DONE or st in _STATUS_FAIL:
        return f"{nack_line(task, repo, num)} reason={nack_reason(status, pr_url)}"
    return None


def monitoring_payloads(event: str, data: str) -> list[str]:
    """Shop payloads (without PRIVMSG prefix) for one provider stream event."""
    return list(feedback_texts(event, data))


class CloudSeatOutboxWriter:
    """Serialized seat outbox appends for one cloud job (FR #14438)."""

    def __init__(self, outbox: Path, shop: str, task: str, repo: str, num: str) -> None:
        self._outbox = Path(outbox)
        self._shop = (shop or "").strip()
        self._task = (task or "FR").strip()
        self._repo = (repo or "").strip()
        self._num = str(num or "").strip()
        self._terminal_sent = False

    def append_monitoring(self, event: str, data: str) -> list[str]:
        written: list[str] = []
        for payload in monitoring_payloads(event, data):
            append_seat_outbox(self._outbox, self._shop, payload)
            written.append(payload)
        return written

    def append_terminal(self, status: str, pr_url: str = "") -> str | None:
        if self._terminal_sent:
            return None
        wire = terminal_wire(self._task, self._repo, self._num, status, pr_url)
        if not wire:
            return None
        append_seat_outbox(self._outbox, self._shop, wire)
        self._terminal_sent = True
        return wire