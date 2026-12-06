# -*- coding: utf-8 -*-
"""Digest dispatch on the same host and path family as the report.

Frames go to subscribers when the change happens. Publishing does not write
the stored digest document.
"""
from __future__ import annotations

PATH = "/bob/v1/report/ws"
DISPATCH_DEADLINE_S = 2.0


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
