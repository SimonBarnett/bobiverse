# FR-C: publish agent.exe seats as cursorN

Child of the theme pack `bob/docs/feature-request-seat-gate-before-helo-2026-12-02.md`.

Depends-on: #12511

## Objective

Shop and digest nicks for agent.exe seats are `{machine}-cursorN`. `{machine}-cloudN` is not registered for a new seat. Copilot nicks stay `{machine}-copilotN`.

LOCKED

## Success

| id | metric | target | how measured | fail-when |
|----|--------|--------|--------------|-----------|
| S4 | nick rename | shop and digest publish `{machine}-cursorN` | `pytest common/tests/test_seat_nick_cursor.py` | a new seat still registers `{machine}-cloudN` |

## Shape

Primary: service

LOCKED

## Stack

Default: nick builders in `common/scripts/ear_cloud_workers.py`, `common/scripts/bob_seats.py`, and `common/scripts/ear_cursor_cloud_pair.py`.

Why: `cloud_nicks` still returns `{machine}-cloud1` and `{machine}-cloud2`.

Why-not: do not rename `ear_cloud_workers.py` and do not rename Copilot nicks.

LOCKED

## Architecture

Caption: the published agent.exe nick changes. Copilot and the Python module name stay.

```mermaid
flowchart LR
  agentExe --> cursorN
  copilotSeat --> copilotN
  cloudN --> dropped
```

LOCKED

## Screens

No product UI. `bob/docs/mocks/seat-gate-before-helo/`.

## LOCKED

- S4.

## UNKNOWN

- None.
