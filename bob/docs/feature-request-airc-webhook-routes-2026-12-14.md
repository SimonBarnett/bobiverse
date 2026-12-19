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

## Implementation notes (FR #14731 / PR #14741)

- Route handler: `common/scripts/bobairc.py` via `common/scripts/bobcallback.py` (`POST /bob/v1/airc/<kind>`).
- Rejects return HTTP **200** with JSON `error` capped at **64** characters; accepts return `{"error":""}`. The `stack` field is refused.
- Rows land in database **airc** on `walrus\BOB` (`DATABASE=airc`); CI uses the in-memory/sqlite stand-in in tests.
- Public `https://bob.ntsa.uk/bob/v1/airc/*` needs IIS rewrite (**FR #14734**); loopback `:7700` serves BobCallback today.
- Operator docs: `jeeves/docs/webhooks.md` and generated `jeeves/www/irc-ntsa/docs/webhooks/airc-procedure.html` from `common/scripts/bob_webhook_docs.py` (`common/tests/test_fr14741_airc_webhook_docs.py` pins the registry).
