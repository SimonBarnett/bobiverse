#!/usr/bin/env python3
"""POST /bob/v1/airc/<kind> inserts one Priority envelope into database airc.

No shared secret. JSON {"error":""} accepts. A non-empty error is at most 64
characters. The Priority stack is not a field and is not stored.
"""
from __future__ import annotations

import json
import os
import zlib
from datetime import datetime, timezone
from typing import Any

PREFIX = "/bob/v1/airc/"
KINDS = frozenset(
    {
        "procedure",
        "form",
        "interface",
        "report",
        "action",
        "include",
        "triggers",
        "columns",
        "steps",
        "links",
    }
)
KIND_TYPE = {
    "procedure": "P",
    "form": "F",
    "interface": "I",
    "report": "R",
    "action": "A",
    "include": "N",
}


def is_airc_post_route(route: str) -> bool:
    kind = (route or "")[len(PREFIX) :] if (route or "").startswith(PREFIX) else ""
    return kind in KINDS


def _err(message: str) -> tuple[int, bytes]:
    text = (message or "rejected")[:64]
    return 200, json.dumps({"error": text}).encode("utf-8")


def _ok() -> tuple[int, bytes]:
    return 200, b'{"error":""}'


def _parse_when(raw: Any) -> datetime:
    if isinstance(raw, datetime):
        return raw
    text = str(raw or "").strip()
    if not text:
        raise ValueError("snapshot_at required")
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def _need(payload: dict, *keys: str) -> None:
    for key in keys:
        if payload.get(key) in (None, ""):
            raise ValueError(f"{key} required")


class MemoryStore:
    """In-memory stand-in for database airc. Tests use this."""

    def __init__(self) -> None:
        self.rows: dict[str, list[dict]] = {}

    def add(self, table: str, row: dict) -> None:
        self.rows.setdefault(table, []).append(dict(row))


def _table_id(name: str) -> int:
    return zlib.crc32(name.encode("utf-8")) & 0x7FFFFFFF or 1


def insert_envelope(store: MemoryStore, kind: str, payload: dict) -> None:
    if not isinstance(payload, dict):
        raise ValueError("JSON object required")
    if "stack" in payload:
        raise ValueError("stack is not stored")
    if kind == "triggers" and "body" in payload and "form" not in payload and "exec" not in payload:
        _need(payload, "trigger_code_id", "body")
        store.add("trigger_code", {"trigger_code_id": str(payload["trigger_code_id"]), "body": str(payload["body"])})
        return
    _need(payload, "installation_url", "send_id", "snapshot_at", "taken_by")
    when = _parse_when(payload["snapshot_at"])
    url = str(payload["installation_url"])
    send_id = str(payload["send_id"])
    taken = str(payload["taken_by"])
    meta = {"installation_url": url, "snapshot_at": when, "taken_by": taken, "send_id": send_id}
    store.add("installation", {"url": url})
    store.add("send", {"send_id": send_id, "installation_url": url, "snapshot_at": when, "taken_by": taken})
    if kind in KIND_TYPE:
        _need(payload, "exec", "ename")
        store.add("exec", {**meta, "exec": int(payload["exec"]), "ename": str(payload["ename"]), "type": str(payload.get("type") or KIND_TYPE[kind])[:1], "title": str(payload.get("title") or "")})
        return
    if kind == "triggers":
        _need(payload, "trig", "trigger_code_id", "textline")
        store.add("triggers", {**meta, "trig": int(payload["trig"]), "trigname": str(payload.get("trigname") or "")})
        line = {**meta, "form": int(payload.get("form") or payload.get("exec") or 0), "trig": int(payload["trig"]), "textline": int(payload["textline"]), "incform": int(payload.get("incform") or 0), "trigger_code_id": str(payload["trigger_code_id"])}
        if payload.get("name"):
            store.add("formcltrigtext", {**line, "name": str(payload["name"])})
        else:
            store.add("formtrigtext", line)
        return
    if kind == "columns":
        if payload.get("form") not in (None, ""):
            _need(payload, "name")
            store.add("formclmns", {**meta, "form": int(payload["form"]), "name": str(payload["name"]), "title": str(payload.get("title") or ""), "type": str(payload.get("type") or ""), "width": int(payload.get("width") or 0), "pos": payload.get("pos")})
            return
        _need(payload, "table", "cname")
        tid = payload["table"] if isinstance(payload["table"], int) else _table_id(str(payload["table"]))
        tname = str(payload.get("tname") or payload["table"])
        col_size = int(payload.get("size") or 0)
        table_size = int(payload["tsize"]) if payload.get("tsize") not in (None, "") else col_size
        store.add("catalog", {**meta, "table_id": int(tid), "tname": tname, "size": table_size})
        store.add("columns", {**meta, "table_id": int(tid), "cname": str(payload["cname"]), "title": str(payload.get("title") or ""), "type": str(payload.get("type") or ""), "width": int(payload.get("width") or 0), "size": col_size})
        return
    if kind == "steps":
        _need(payload, "prog", "pos")
        if payload.get("text") is not None or payload.get("textline") is not None:
            _need(payload, "textline", "text")
            store.add("programstext", {**meta, "prog": int(payload["prog"]), "textline": int(payload["textline"]), "text": str(payload["text"])})
        else:
            store.add("progparam", {**meta, "prog": int(payload["prog"]), "pos": int(payload["pos"]), "name": str(payload.get("name") or ""), "type": str(payload.get("type") or ""), "expr": str(payload.get("expr") or "")})
        if payload.get("exec") not in (None, ""):
            store.add("programs", {**meta, "exec": int(payload["exec"]), "prog": int(payload["prog"]), "pos": int(payload["pos"]), "execrun": int(payload.get("execrun") or 0)})
        return
    if kind == "links":
        if payload.get("fatform") not in (None, ""):
            _need(payload, "sonform", "pos")
            store.add("formlinks", {**meta, "fatform": int(payload["fatform"]), "sonform": int(payload["sonform"]), "pos": int(payload["pos"])})
            return
        _need(payload, "oform", "tform", "tcol")
        store.add("formjoins", {**meta, "oform": int(payload["oform"]), "tform": int(payload["tform"]), "tname": str(payload.get("tname") or ""), "oname": str(payload.get("oname") or ""), "tcol": str(payload["tcol"]), "weight": int(payload.get("weight") or 0)})
        return
    raise ValueError("unknown kind")


def read_context(store: MemoryStore, *, installation_url: str | None = None, send_id: str | None = None) -> dict:
    def keep(row: dict) -> bool:
        if send_id and str(row.get("send_id")) != str(send_id) and "url" not in row:
            if row.get("trigger_code_id") and "body" in row and "send_id" not in row:
                return True
            return False
        if installation_url and row.get("installation_url") not in (None, installation_url) and row.get("url") != installation_url:
            if "body" in row and "send_id" not in row:
                return True
            return False
        return True

    out = {name: [dict(r) for r in rows if keep(r)] for name, rows in store.rows.items()}
    return out


def handle_post(route: str, body: bytes, store: MemoryStore | None = None) -> tuple[int, bytes]:
    kind = route[len(PREFIX) :]
    if kind not in KINDS:
        return _err("unknown kind")
    try:
        payload = json.loads(body.decode("utf-8") if isinstance(body, (bytes, bytearray)) else body)
    except (UnicodeDecodeError, ValueError):
        return _err("JSON object required")
    target = store if store is not None else SqlStore()
    try:
        insert_envelope(target, kind, payload)
    except Exception as exc:
        return _err(str(exc) or "rejected")
    return _ok()


class SqlStore:
    """pyodbc writer for database airc on walrus\\BOB. Same integrated security as gitjobs."""

    def __init__(self) -> None:
        self._conn = None

    def _connection(self):
        if self._conn is not None:
            return self._conn
        import pyodbc

        from gitjobs_conn import _default_odbc_driver

        server = os.environ.get("BOB_AIRC_SERVER", "").strip() or os.environ.get("BOB_GITJOBS_SERVER", "").strip() or r"walrus\BOB"
        driver = os.environ.get("BOB_GITJOBS_ODBC_DRIVER", "").strip() or _default_odbc_driver()
        cs = f"DRIVER={{{driver}}};SERVER={server};DATABASE=airc;Trusted_Connection=yes;Encrypt=yes;TrustServerCertificate=yes;"
        self._conn = pyodbc.connect(cs, timeout=30)
        return self._conn

    def add(self, table: str, row: dict) -> None:
        conn = self._connection()
        cur = conn.cursor()
        if table == "installation":
            cur.execute("IF NOT EXISTS (SELECT 1 FROM dbo.installation WHERE url=?) INSERT INTO dbo.installation(url) VALUES (?)", row["url"], row["url"])
        elif table == "send":
            cur.execute(
                "IF NOT EXISTS (SELECT 1 FROM dbo.send WHERE send_id=?) INSERT INTO dbo.send(send_id, installation_url, snapshot_at, taken_by) VALUES (?,?,?,?)",
                row["send_id"], row["send_id"], row["installation_url"], row["snapshot_at"], row["taken_by"],
            )
        elif table == "trigger_code":
            cur.execute(
                "IF NOT EXISTS (SELECT 1 FROM dbo.trigger_code WHERE trigger_code_id=?) INSERT INTO dbo.trigger_code(trigger_code_id, body) VALUES (?,?)",
                row["trigger_code_id"], row["trigger_code_id"], row["body"],
            )
        elif table == "exec":
            cur.execute(
                "UPDATE dbo.[exec] SET taken_by=?, send_id=?, ename=?, [type]=?, title=? "
                "WHERE installation_url=? AND snapshot_at=? AND [exec]=?; "
                "IF @@ROWCOUNT=0 INSERT INTO dbo.[exec](installation_url, snapshot_at, taken_by, send_id, [exec], ename, [type], title) "
                "VALUES (?,?,?,?,?,?,?,?)",
                row["taken_by"], row["send_id"], row["ename"], row["type"], row["title"],
                row["installation_url"], row["snapshot_at"], row["exec"],
                row["installation_url"], row["snapshot_at"], row["taken_by"], row["send_id"], row["exec"], row["ename"], row["type"], row["title"],
            )
        elif table == "formtrigtext":
            self._stub_exec(cur, row, row["form"])
            cur.execute(
                "IF NOT EXISTS (SELECT 1 FROM dbo.formtrigtext WHERE installation_url=? AND snapshot_at=? AND form=? AND trig=? AND textline=?) "
                "INSERT INTO dbo.formtrigtext(installation_url, snapshot_at, taken_by, send_id, form, trig, textline, incform, trigger_code_id) VALUES (?,?,?,?,?,?,?,?,?)",
                row["installation_url"], row["snapshot_at"], row["form"], row["trig"], row["textline"],
                row["installation_url"], row["snapshot_at"], row["taken_by"], row["send_id"], row["form"], row["trig"], row["textline"], row["incform"], row["trigger_code_id"],
            )
        elif table == "formcltrigtext":
            self._stub_exec(cur, row, row["form"])
            cur.execute(
                "IF NOT EXISTS (SELECT 1 FROM dbo.formcltrigtext WHERE installation_url=? AND snapshot_at=? AND form=? AND name=? AND trig=? AND textline=?) "
                "INSERT INTO dbo.formcltrigtext(installation_url, snapshot_at, taken_by, send_id, form, name, trig, textline, incform, trigger_code_id) VALUES (?,?,?,?,?,?,?,?,?,?)",
                row["installation_url"], row["snapshot_at"], row["form"], row["name"], row["trig"], row["textline"],
                row["installation_url"], row["snapshot_at"], row["taken_by"], row["send_id"], row["form"], row["name"], row["trig"], row["textline"], row["incform"], row["trigger_code_id"],
            )
        elif table == "triggers":
            cur.execute(
                "IF NOT EXISTS (SELECT 1 FROM dbo.triggers WHERE installation_url=? AND snapshot_at=? AND trig=?) "
                "INSERT INTO dbo.triggers(installation_url, snapshot_at, taken_by, send_id, trig, trigname) VALUES (?,?,?,?,?,?)",
                row["installation_url"], row["snapshot_at"], row["trig"],
                row["installation_url"], row["snapshot_at"], row["taken_by"], row["send_id"], row["trig"], row["trigname"],
            )
        elif table == "formclmns":
            self._stub_exec(cur, row, row["form"])
            cur.execute(
                "IF NOT EXISTS (SELECT 1 FROM dbo.formclmns WHERE installation_url=? AND snapshot_at=? AND form=? AND name=?) "
                "INSERT INTO dbo.formclmns(installation_url, snapshot_at, taken_by, send_id, form, name, title, [type], width, pos) VALUES (?,?,?,?,?,?,?,?,?,?)",
                row["installation_url"], row["snapshot_at"], row["form"], row["name"],
                row["installation_url"], row["snapshot_at"], row["taken_by"], row["send_id"], row["form"], row["name"], row["title"], row["type"], row["width"], row.get("pos"),
            )
        elif table == "catalog":
            cur.execute(
                "UPDATE dbo.catalog SET size=? WHERE installation_url=? AND snapshot_at=? AND [table]=?; "
                "IF @@ROWCOUNT=0 INSERT INTO dbo.catalog(installation_url, snapshot_at, taken_by, send_id, [table], tname, size) VALUES (?,?,?,?,?,?,?)",
                row["size"], row["installation_url"], row["snapshot_at"], row["table_id"],
                row["installation_url"], row["snapshot_at"], row["taken_by"], row["send_id"], row["table_id"], row["tname"], row["size"],
            )
        elif table == "columns":
            cur.execute(
                "IF NOT EXISTS (SELECT 1 FROM dbo.[columns] WHERE installation_url=? AND snapshot_at=? AND [table]=? AND cname=?) "
                "INSERT INTO dbo.[columns](installation_url, snapshot_at, taken_by, send_id, [table], cname, title, [type], width, size) VALUES (?,?,?,?,?,?,?,?,?,?)",
                row["installation_url"], row["snapshot_at"], row["table_id"], row["cname"],
                row["installation_url"], row["snapshot_at"], row["taken_by"], row["send_id"], row["table_id"], row["cname"], row["title"], row["type"], row["width"], row["size"],
            )
        elif table == "progparam":
            self._stub_exec(cur, row, row["prog"])
            cur.execute(
                "IF NOT EXISTS (SELECT 1 FROM dbo.progparam WHERE installation_url=? AND snapshot_at=? AND prog=? AND pos=?) "
                "INSERT INTO dbo.progparam(installation_url, snapshot_at, taken_by, send_id, prog, pos, name, [type], expr) VALUES (?,?,?,?,?,?,?,?,?)",
                row["installation_url"], row["snapshot_at"], row["prog"], row["pos"],
                row["installation_url"], row["snapshot_at"], row["taken_by"], row["send_id"], row["prog"], row["pos"], row["name"], row["type"], row["expr"],
            )
        elif table == "programstext":
            cur.execute(
                "IF NOT EXISTS (SELECT 1 FROM dbo.programstext WHERE installation_url=? AND snapshot_at=? AND prog=? AND textline=?) "
                "INSERT INTO dbo.programstext(installation_url, snapshot_at, taken_by, send_id, prog, textline, [text]) VALUES (?,?,?,?,?,?,?)",
                row["installation_url"], row["snapshot_at"], row["prog"], row["textline"],
                row["installation_url"], row["snapshot_at"], row["taken_by"], row["send_id"], row["prog"], row["textline"], row["text"],
            )
        elif table == "programs":
            self._stub_exec(cur, row, row["exec"])
            cur.execute(
                "IF NOT EXISTS (SELECT 1 FROM dbo.programs WHERE installation_url=? AND snapshot_at=? AND [exec]=? AND pos=?) "
                "INSERT INTO dbo.programs(installation_url, snapshot_at, taken_by, send_id, [exec], prog, pos, execrun) VALUES (?,?,?,?,?,?,?,?)",
                row["installation_url"], row["snapshot_at"], row["exec"], row["pos"],
                row["installation_url"], row["snapshot_at"], row["taken_by"], row["send_id"], row["exec"], row["prog"], row["pos"], row["execrun"],
            )
        elif table == "formlinks":
            self._stub_exec(cur, row, row["fatform"])
            self._stub_exec(cur, row, row["sonform"])
            cur.execute(
                "IF NOT EXISTS (SELECT 1 FROM dbo.formlinks WHERE installation_url=? AND snapshot_at=? AND fatform=? AND sonform=?) "
                "INSERT INTO dbo.formlinks(installation_url, snapshot_at, taken_by, send_id, fatform, sonform, pos) VALUES (?,?,?,?,?,?,?)",
                row["installation_url"], row["snapshot_at"], row["fatform"], row["sonform"],
                row["installation_url"], row["snapshot_at"], row["taken_by"], row["send_id"], row["fatform"], row["sonform"], row["pos"],
            )
        elif table == "formjoins":
            self._stub_exec(cur, row, row["oform"])
            cur.execute(
                "IF NOT EXISTS (SELECT 1 FROM dbo.formjoins WHERE installation_url=? AND snapshot_at=? AND oform=? AND tform=? AND tcol=?) "
                "INSERT INTO dbo.formjoins(installation_url, snapshot_at, taken_by, send_id, oform, tform, tname, oname, tcol, weight) VALUES (?,?,?,?,?,?,?,?,?,?)",
                row["installation_url"], row["snapshot_at"], row["oform"], row["tform"], row["tcol"],
                row["installation_url"], row["snapshot_at"], row["taken_by"], row["send_id"], row["oform"], row["tform"], row["tname"], row["oname"], row["tcol"], row["weight"],
            )
        else:
            raise ValueError(f"unknown table {table}")
        conn.commit()

    def _stub_exec(self, cur, row: dict, exec_id: int) -> None:
        cur.execute(
            "IF NOT EXISTS (SELECT 1 FROM dbo.[exec] WHERE installation_url=? AND snapshot_at=? AND [exec]=?) "
            "INSERT INTO dbo.[exec](installation_url, snapshot_at, taken_by, send_id, [exec], ename, [type], title) "
            "VALUES (?,?,?,?,?,?,'F','')",
            row["installation_url"], row["snapshot_at"], int(exec_id),
            row["installation_url"], row["snapshot_at"], row["taken_by"], row["send_id"], int(exec_id), str(int(exec_id)),
        )
