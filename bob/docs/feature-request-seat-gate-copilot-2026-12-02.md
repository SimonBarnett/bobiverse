# FR-B: Copilot gate before HELO

Child of the theme pack `bob/docs/feature-request-seat-gate-before-helo-2026-12-02.md`.

Depends-on: #12511

## Objective

A `{machine}-copilotN` seat with no usable Copilot sign-in or zero allowance is not started and does not HELO. The nick pattern stays `{machine}-copilotN`.

LOCKED

## Success

| id | metric | target | how measured | fail-when |
|----|--------|--------|--------------|-----------|
| S2 | Copilot start gate | unsigned or zero-allowance `{machine}-copilotN` does not JOIN or HELO | `pytest common/tests/test_seat_gate_copilot.py` | Copilot nick still HELOs |

## Shape

Primary: service

LOCKED

## Stack

Default: `common/scripts/ear_copilot_seat.py` and `pytest common/tests/test_seat_gate_copilot.py`.

Why: Copilot repeats HELO on IRC 001 and is not covered by `cloud_seat_block_reason`.

Why-not: do not change the Copilot nick in this slice.

LOCKED

## Architecture

Caption: Copilot uses the same pass or ear-error choice, with its own allowance check.

```mermaid
flowchart TD
  ear[BobEar] --> check[CopilotAllowance]
  check -->|pass| start[StartSeat]
  start --> helo[ShopHELO]
  check -->|fail| err[EarShopError]
```

LOCKED

## Screens

No product UI. `bob/docs/mocks/seat-gate-before-helo/`.

## LOCKED

- S2. Nick stays `{machine}-copilotN`.

## UNKNOWN

- Whether the ear error line is the FR-A helper or a local call.
