# FR-A: chair digest websocket dispatch

Repo: SimonBarnett/bobiverse
Theme: docs/feature-request-digest-ws-2026-12-04.md
Depends-on: #13160

## Goal

The digest chair sends one websocket frame for each machine online or offline change and each seat nick, state, or working_on change.

## Deliverables

- A websocket on the same host and path family as the existing digest report.
- One frame per change, sent when the change happens.
- The frame is sent even when the stored digest document does not yet contain that change.

## Testable

`pytest bob/tests/test_digest_ws_dispatch.py` covers a subscriber receiving that frame within 2 seconds when the stored digest was not updated.
