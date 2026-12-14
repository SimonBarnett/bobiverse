#!/usr/bin/env python3
"""Read installed Priority tree snapshots for agent context (FR #14731)."""
from __future__ import annotations

from typing import Any

from airc_store import _tbl


def read_context(conn, backend: str, installation_url: str, exec_id: int) -> dict[str, Any]:
    """Return procedure exec row, columns, triggers, and linked interface exec rows."""
    url = str(installation_url or "").strip()
    ex = int(exec_id)
    exec_t = _tbl(backend, "exec")
    col_t = _tbl(backend, "columns")
    trig_t = _tbl(backend, "triggers")
    link_t = _tbl(backend, "formlinks")

    proc = conn.execute(
        f"SELECT exec, ename, type, title, tname, snapshot_at, taken_by "
        f"FROM {exec_t} WHERE installation_url=? AND exec=?",
        (url, ex),
    ).fetchone()
    if proc is None:
        return {"installation_url": url, "exec": ex, "found": False}

    columns = [
        {
            "column_id": r[0],
            "name": r[1],
            "snapshot_at": r[2],
            "taken_by": r[3],
        }
        for r in conn.execute(
            f"SELECT column_id, name, snapshot_at, taken_by FROM {col_t} "
            f"WHERE installation_url=? AND exec=? ORDER BY column_id",
            (url, ex),
        ).fetchall()
    ]

    triggers = [
        {
            "form": r[0],
            "trig": r[1],
            "textline": r[2],
            "trigname": r[3],
            "trigger_code_id": r[4],
        }
        for r in conn.execute(
            f"SELECT form, trig, textline, trigname, trigger_code_id FROM {trig_t} "
            f"WHERE installation_url=? ORDER BY form, trig, textline",
            (url,),
        ).fetchall()
    ]

    interfaces: list[dict[str, Any]] = []
    for linkno, exec_link in conn.execute(
        f"SELECT linkno, exec_link FROM {link_t} WHERE installation_url=? AND form=? "
        f"ORDER BY linkno",
        (url, ex),
    ).fetchall():
        iface = conn.execute(
            f"SELECT exec, ename, type, title FROM {exec_t} "
            f"WHERE installation_url=? AND exec=?",
            (url, int(exec_link)),
        ).fetchone()
        if iface:
            interfaces.append(
                {
                    "linkno": int(linkno),
                    "exec": int(iface[0]),
                    "ename": iface[1],
                    "type": iface[2],
                    "title": iface[3],
                }
            )

    return {
        "installation_url": url,
        "exec": ex,
        "found": True,
        "procedure": {
            "exec": int(proc[0]),
            "ename": proc[1],
            "type": proc[2],
            "title": proc[3],
            "tname": proc[4],
            "snapshot_at": proc[5],
            "taken_by": proc[6],
        },
        "columns": columns,
        "triggers": triggers,
        "interfaces": interfaces,
    }