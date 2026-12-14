# FR-C Priority DBI send

Depends-on: (none)

## Goal

Install the Priority procedure that walks the whole tree with no 5000-step cap and POSTs each kind to `/bob/v1/airc/<kind>` with linking keys. The stack is not sent.

## Success

| id | metric | target | how measured | fail-when |
|----|--------|--------|--------------|-----------|
| S1 | DBI send source | procedure posts kind paths and has no 5000 stop | `pytest bob/tests/test_airc_dbi_send.py` | source stops at 5000 or sends one numbered dump |

## Shape

Primary: service

LOCKED

## Testable

`pytest bob/tests/test_airc_dbi_send.py` in CI. Host install of the procedure on Priority is this issue and is not mixed into the route code issue.
