# Feature request: live digest websocket

Date: 2026-12-04
Repo: SimonBarnett/bobiverse
Depends-on: (none)

Filed digest: #13160. Children: #13161 FR-A, #13162 FR-B, #13163 FR-C. All on hold.

## Objective

The open Bob ear digest dialog paints a fleet or seat change within 2 seconds because the chair dispatches that change on a digest websocket. The stored digest snapshot is not a gate.

LOCKED

## Success

| id | metric | target | how measured | fail-when |
|----|--------|--------|--------------|-----------|
| S1 | dispatch to open dialog | paint within 2 seconds of the change | `pytest bob/tests/test_digest_ws_dispatch.py` asserts a subscriber received one machine or seat frame within 2s and the dialog model painted it, including when the stored digest was not updated | the open dialog still shows the previous snapshot 2 seconds after the change while the socket is connected |

LOCKED

## Shape

Primary: service

The tray dialog is the existing subscriber. This slice does not add a website or an app.

LOCKED

## Stack

Default: the digest chair that already serves `https://bob.ntsa.uk/bob/v1/report`, plus the tray client (`Watch-BobTray.ps1` `trayDigestTimer`, `BobTray.cs`).

Why: fleet changes already arrive at that chair. The socket is another path on the same host. The tray already paints the digest dialog.

Why-not: a new hostname, a third-party realtime service, or a second digest store. A GET of the stored digest is not the trigger and is not required before the push.

LOCKED

## Architecture

Each open dialog subscribes to fleet dispatches. A box-local socket would miss other shops. The chair sends the change when it happens. Writing the digest document can follow. It is not a gate.

The chair dispatches a change to every open dialog before the stored digest has to contain it.

```mermaid
sequenceDiagram
  participant Ear
  participant Chair
  participant Dialog
  Ear->>Chair: change
  Chair->>Dialog: dispatch
  Dialog->>Dialog: paint
```

Connected: the dialog paints from the push. While the socket is up, the slow poll must not overwrite a newer frame with an older GET.

Disconnected or handshake failed: keep the existing timer GET. The dialog must not go blank. Show disconnected on the existing dialog.

Trust: same audience as today's report GET. No new secret. Do not put a token in the socket URL.

LOCKED

## Screens

No new product page. Wireframes for the existing dialog states live in `docs/mocks/digest-ws/` (`home.html` connected, `empty.html` no fleet rows, `error.html` socket down and timer fallback).

## Gap

`trayDigestTimer` in `bob/tray/tools/Watch-BobTray.ps1` refreshes on an interval of at least 5 seconds. `bob/tray/dialogs/BobTray.cs` also polls about every 60 seconds into `run\tray-digest-pools.json`. The dialog can stay on a stale snapshot. There is no websocket dispatch of a machine online/offline change or a seat nick, state, or `working_on` change.

## Slices

Filed. One Goal each. Index: `docs/fr-index-digest-ws-2026-12-04.md`. Digest #13160. Children stay on hold.

- FR-A: chair dispatches one frame per change even when the stored digest does not yet contain it.
- FR-B: the open dialog subscribes and paints within 2 seconds, and a slower poll does not clobber a newer frame.
- FR-C: socket down falls back to the existing timer GET and the dialog shows disconnected.

## Out of scope

New repo. New screens. Build dispatch from the Plan seat. UAT stamp. Tokens in the socket URL. Invented zero counts.
