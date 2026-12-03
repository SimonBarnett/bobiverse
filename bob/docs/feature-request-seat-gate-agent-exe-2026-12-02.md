# FR-A: agent.exe gate before HELO

Child of the theme pack `bob/docs/feature-request-seat-gate-before-helo-2026-12-02.md`.

Depends-on: #12511

## Objective

An `{machine}-cursorN` seat whose agent.exe is unsigned or has zero token headroom is not started and does not HELO. A signed-in seat with headroom still HELOs and says !bored.

LOCKED

## Success

| id | metric | target | how measured | fail-when |
|----|--------|--------|--------------|-----------|
| S1 | agent.exe start gate | unsigned or zero-headroom `{machine}-cursorN` does not JOIN or HELO | `pytest common/tests/test_seat_gate_agent_exe.py` | nick still HELOs or the process starts |
| S3 | healthy agent.exe | signed-in `{machine}-cursorN` with headroom sends HELO and !bored | `pytest common/tests/test_seat_gate_agent_exe.py` | a healthy seat is blocked |

## Shape

Primary: service

LOCKED

## Stack

Default: `common/scripts/ear_cloud_workers.py` and `pytest common/tests/test_seat_gate_agent_exe.py`.

Why: `run_one_seat` already returns before connect on a Cursor token block, but only via `agent.cmd`, and the failure is not a shop line from the ear.

Why-not: do not rename the module in this slice.

LOCKED

## Architecture

Caption: agent.exe is checked before IRC connect. Failure is an ear shop line.

```mermaid
flowchart TD
  ear[BobEar] --> check[SignInAndTokens]
  check -->|pass| start[StartSeat]
  start --> helo[ShopHELO]
  check -->|fail| err[EarShopError]
```

LOCKED

## Screens

No product UI. `bob/docs/mocks/seat-gate-before-helo/`.

## LOCKED

- S1 and S3.

## UNKNOWN

- None.
