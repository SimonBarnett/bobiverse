# FR-D SQL table install

Depends-on: (none)

## Goal

Install the 3NF tables in the walrus `\bob` git database. Every kind table has `installation_url`, `snapshot_at`, and `taken_by`. Trigger bodies live only in `trigger_code`.

## Success

| id | metric | target | how measured | fail-when |
|----|--------|--------|--------------|-----------|
| S1 | Schema file | tables listed in the theme vision exist in the SQL install script | `pytest bob/tests/test_airc_schema.py` | a kind table or `trigger_code` is missing |

## Shape

Primary: service

LOCKED

## Testable

`pytest bob/tests/test_airc_schema.py` in CI.
