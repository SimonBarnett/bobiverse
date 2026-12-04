# FR-B: open digest dialog paints the dispatch

Repo: SimonBarnett/bobiverse
Theme: docs/feature-request-digest-ws-2026-12-04.md
Depends-on: #13160, #13161

## Goal

The open digest dialog subscribes to the chair websocket and paints a dispatched machine or seat change within 2 seconds.

## Deliverables

- The open dialog applies the dispatch frame to its model.
- While the socket is connected, trayDigestTimer and the BobTray.cs poll do not overwrite a newer frame with an older GET.

## Testable

`pytest bob/tests/test_digest_ws_dispatch.py` asserts the dialog model matches the dispatched frame within 2 seconds, and a later slower poll fixture does not restore the previous snapshot.
