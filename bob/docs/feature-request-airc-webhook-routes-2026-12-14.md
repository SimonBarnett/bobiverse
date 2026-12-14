# FR-A airc kind routes

Depends-on: #14730

## Goal

Accept one JSON envelope per kind on `/bob/v1/airc/<kind>` and write relational rows. Do not store the stack.

## Success

| id | metric | target | how measured | fail-when |
|----|--------|--------|--------------|-----------|
| S1 | Procedure route | `POST /bob/v1/airc/procedure` inserts the exec row and returns empty `error` | `pytest bob/tests/test_airc_kind_routes.py` | missing row, stack column stored, or `error` non-empty |

## Shape

Primary: service

LOCKED

## Testable

`pytest bob/tests/test_airc_kind_routes.py` in CI.
