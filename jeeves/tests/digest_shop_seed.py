"""FR #13213 test seeding: idle digest fixtures need shop_irc_nicks, not worker_list alone."""
from __future__ import annotations

from typing import Any

_DEFAULT_TS = "2026-10-06T10:00:00Z"


def stamp_shop_irc_nicks(
    machine_ent: dict[str, Any],
    *extra: str,
    ts: str = _DEFAULT_TS,
) -> None:
    """Mirror live NAMES: every worker_list nick is in the shop snapshot."""
    seen: list[str] = []
    lower = set()

    def _add(nick: str) -> None:
        n = str(nick or "").strip()
        if not n:
            return
        k = n.lower()
        if k in lower:
            return
        lower.add(k)
        seen.append(n)

    for w in machine_ent.get("worker_list") or []:
        if isinstance(w, dict):
            _add(str(w.get("nick") or ""))
    for nick in extra:
        _add(nick)
    if seen:
        machine_ent["shop_irc_nicks"] = seen
        machine_ent["shop_members_ts"] = ts