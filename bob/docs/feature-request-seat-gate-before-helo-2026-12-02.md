# Vision: seat gate before HELO

Theme pack for the Bob ear. Child packs are one acceptance row each.
Index: `bob/docs/fr-index-seat-gate-before-helo-2026-12-02.md`.

Depends-on: (none)

## Objective

The Bob ear never publishes a shop seat that cannot take work. An agent.exe seat is `{machine}-cursorN`. A Copilot seat stays `{machine}-copilotN`. A failed sign-in or token check is one shop error from the ear, not HELO.

LOCKED

## Success

| id | metric | target | how measured | fail-when |
|----|--------|--------|--------------|-----------|
| S1 | agent.exe start gate | unsigned or zero-headroom `{machine}-cursorN` does not JOIN or HELO | `pytest common/tests/test_seat_gate_agent_exe.py` | nick still HELOs or the process starts |
| S2 | Copilot start gate | unsigned or zero-allowance `{machine}-copilotN` does not JOIN or HELO | `pytest common/tests/test_seat_gate_copilot.py` | Copilot nick still HELOs |
| S3 | healthy agent.exe | signed-in `{machine}-cursorN` with headroom sends HELO and !bored | `pytest common/tests/test_seat_gate_agent_exe.py` | a healthy seat is blocked |
| S4 | nick rename | shop and digest publish `{machine}-cursorN` | `pytest common/tests/test_seat_nick_cursor.py` | a new seat still registers `{machine}-cloudN` |

## Shape

Primary: service

Hybrid note: the ear is the product. Shop text is delivery. No product UI.

LOCKED

## Stack

Default: Windows Python in `common/scripts` (`ear_cloud_workers.py`, `ear_copilot_seat.py`, `bob_seats.py`) and pytest in `common/tests`.

Why: the ear already starts these seats and already reads Cursor, Grok, and Copilot fuel.

Why-not: no new service, no Airc console, no new secret store.

LOCKED

## Architecture

The ear checks sign-in and token headroom, then either starts the seat or speaks the error itself. The seat nick is not on IRC when the check fails, so the line is from `Bob-<machine>`.

Caption: the ear either starts a seat that can work or posts the shop error itself.

```mermaid
flowchart TD
  ear[BobEar] --> check[SignInAndTokens]
  check -->|pass| start[StartSeat]
  start --> helo[ShopHELO]
  check -->|fail| err[EarShopError]
```

Caption: published nicks after the rename, and which nick stays put.

```mermaid
flowchart LR
  agentExe --> cursorN
  copilotSeat --> copilotN
  cloudN --> dropped
```

LOCKED

## Screens

No product UI. Stubs live in `bob/docs/mocks/seat-gate-before-helo/`.

| id | file | state |
|----|------|-------|
| M1 | bob/docs/mocks/seat-gate-before-helo/home.html | no product UI |
| M2 | bob/docs/mocks/seat-gate-before-helo/empty.html | no product UI |
| M3 | bob/docs/mocks/seat-gate-before-helo/error.html | no product UI |

## LOCKED

- Shape is service.
- Gate is signed-in CLI plus token headroom. No Airc console.
- Agent.exe nicks are `{machine}-cursorN`. Copilot nicks stay `{machine}-copilotN`.
- Missing fuel counts block the seat. They are not treated as headroom and they are not invented numbers.

## UNKNOWN

- Whether FR-B shares the ear error helper with FR-A. If it does, FR-B depends on FR-A. If it does not, both depend only on the digest.
