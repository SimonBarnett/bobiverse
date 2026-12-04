# FR-C: socket down uses the timer and shows disconnected

Repo: SimonBarnett/bobiverse
Theme: docs/feature-request-digest-ws-2026-12-04.md
Depends-on: #13160, #13162

## Goal

When the digest websocket is down or the handshake fails, the open dialog keeps the existing timer GET and shows disconnected.

## Deliverables

- Handshake failure and a dropped socket leave the dialog populated from the timer snapshot.
- The existing dialog shows disconnected instead of a live claim on that snapshot.

## Testable

`pytest bob/tests/test_digest_ws_dispatch.py` asserts a failed socket still leaves a timer snapshot on the dialog model and sets the disconnected flag.
