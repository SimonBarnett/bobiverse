# -*- coding: utf-8 -*-
"""Digest dispatch on the same host and path family as the report.

Frames go to subscribers when the change happens. Publishing does not write
the stored digest document. ``LiveSockets`` is the websocket the pool dialog
reads: each text frame is one digest document.
"""
from __future__ import annotations

import base64
import hashlib
import json
import struct
import threading
from typing import Any

PATH = "/bob/v1/report/ws"
DISPATCH_DEADLINE_S = 2.0
_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


class Hub:
    def __init__(self) -> None:
        self.subscribers: list[list[dict]] = []
        self.digest_writes = 0

    def subscribe(self) -> list[dict]:
        box: list[dict] = []
        self.subscribers.append(box)
        return box

    def publish(self, frame: dict) -> None:
        for box in self.subscribers:
            box.append(dict(frame))


class Dialog:
    """Open digest dialog model. A connected socket wins over a slower poll."""

    def __init__(self) -> None:
        self.model: dict | None = None
        self.connected = False
        self.disconnected = False
        self.seq = -1

    def apply_frame(self, frame: dict) -> None:
        self.model = dict(frame)
        self.connected = True
        self.disconnected = False
        try:
            self.seq = int(frame.get("seq") or 0)
        except (TypeError, ValueError):
            self.seq = 0

    def apply_poll(self, snapshot: dict, seq: int) -> None:
        if self.connected and int(seq) <= self.seq:
            return
        self.model = dict(snapshot)
        self.seq = int(seq)

    def on_socket_down(self, timer_snapshot: dict) -> None:
        self.connected = False
        self.disconnected = True
        self.model = dict(timer_snapshot)


def accept_key(sec_websocket_key: str) -> str:
    raw = (str(sec_websocket_key or "").strip() + _GUID).encode("ascii")
    return base64.b64encode(hashlib.sha1(raw).digest()).decode("ascii")


def wants_upgrade(headers: Any) -> bool:
    if headers is None:
        return False
    get = getattr(headers, "get", None)
    if not callable(get):
        return False
    upgrade = str(get("Upgrade") or get("upgrade") or "")
    return "websocket" in upgrade.lower()


def encode_server_frame(text: str) -> bytes:
    payload = text.encode("utf-8")
    n = len(payload)
    if n < 126:
        head = struct.pack("!BB", 0x81, n)
    elif n < 65536:
        head = struct.pack("!BBH", 0x81, 126, n)
    else:
        head = struct.pack("!BBQ", 0x81, 127, n)
    return head + payload


def allow_slower_poll(connected: bool, live_seq: int, poll_seq: int) -> bool:
    """A connected socket keeps a newer frame. The timer poll may paint when the socket is down."""
    if connected and int(poll_seq) < int(live_seq):
        return False
    return True


def frame_has_seats(doc: Any) -> bool:
    """True when a public report document lists at least one seat nick.

    The stored digest file can carry ``machines.*.workers`` as an empty object.
    Publishing that document paints pool percentages and wipes the seat lines.
    """
    if not isinstance(doc, dict):
        return False
    machines = doc.get("machines")
    if not isinstance(machines, dict):
        return False
    for node in machines.values():
        if not isinstance(node, dict):
            continue
        workers = node.get("workers")
        if isinstance(workers, list):
            for row in workers:
                if isinstance(row, str) and row.strip():
                    return True
                if isinstance(row, dict) and str(row.get("nick") or "").strip():
                    return True
        elif isinstance(workers, dict) and workers:
            for key, val in workers.items():
                if isinstance(val, dict) and str(key).strip():
                    return True
    return False


class LiveSockets:
    """Open websocket writers. ``publish`` sends the digest document as one text frame."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._clients: list[Any] = []
        self._latest: bytes | None = None
        self.seq = 0

    def add(self, writer: Any) -> None:
        with self._lock:
            self._clients.append(writer)

    def discard(self, writer: Any) -> None:
        with self._lock:
            self._clients = [c for c in self._clients if c is not writer]

    def publish(self, digest: dict) -> int:
        if not isinstance(digest, dict):
            return self.seq
        with self._lock:
            self.seq += 1
            seq = self.seq
            frame = encode_server_frame(json.dumps(digest, separators=(",", ":")))
            self._latest = frame
            clients = list(self._clients)
        dead: list[Any] = []
        for client in clients:
            try:
                client.write(frame)
                flush = getattr(client, "flush", None)
                if callable(flush):
                    flush()
            except Exception:
                dead.append(client)
        for client in dead:
            self.discard(client)
        return seq

    def replay(self, writer: Any) -> bool:
        """Send the last published report frame to a client that just connected."""
        with self._lock:
            frame = self._latest
        if not frame:
            return False
        writer.write(frame)
        flush = getattr(writer, "flush", None)
        if callable(flush):
            flush()
        return True


live = LiveSockets()


def _read_exact(reader: Any, n: int) -> bytes:
    buf = b""
    while len(buf) < n:
        chunk = reader.read(n - len(buf))
        if not chunk:
            break
        buf += chunk
    return buf


def _read_client_frame(reader: Any) -> tuple[int, bytes] | None:
    head = _read_exact(reader, 2)
    if len(head) < 2:
        return None
    opcode = head[0] & 0x0F
    length = head[1] & 0x7F
    if length == 126:
        ext = _read_exact(reader, 2)
        if len(ext) < 2:
            return None
        length = struct.unpack("!H", ext)[0]
    elif length == 127:
        ext = _read_exact(reader, 8)
        if len(ext) < 8:
            return None
        length = struct.unpack("!Q", ext)[0]
    mask = _read_exact(reader, 4)
    if len(mask) < 4:
        return None
    data = _read_exact(reader, length)
    if len(data) < length:
        return None
    out = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
    return opcode, out


def accept(handler: Any) -> None:
    """Take the HTTP upgrade and hold the socket until the client closes it."""
    key = ""
    try:
        key = str(handler.headers.get("Sec-WebSocket-Key") or "")
    except Exception:
        key = ""
    accept_val = accept_key(key)
    writer = handler.wfile
    try:
        writer.write(
            (
                "HTTP/1.1 101 Switching Protocols\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                "Sec-WebSocket-Accept: " + accept_val + "\r\n"
                "\r\n"
            ).encode("ascii")
        )
        writer.flush()
    except Exception:
        return
    live.add(writer)
    try:
        live.replay(writer)
    except Exception:
        pass
    try:
        while True:
            frame = _read_client_frame(handler.rfile)
            if frame is None:
                break
            opcode, payload = frame
            if opcode == 0x8:
                break
            if opcode == 0x9:
                try:
                    pong = bytes([0x8A, len(payload)]) + payload
                    writer.write(pong)
                    writer.flush()
                except Exception:
                    break
    finally:
        live.discard(writer)
        try:
            handler.close_connection = True
        except Exception:
            pass
