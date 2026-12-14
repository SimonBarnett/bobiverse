# FR-D SQL table install

Depends-on: #14730

## Goal

Install `bob/sql/airc/001_airc.sql` on the walrus `\bob` SQL Server. The script creates database `airc` (not the `gitjobs` database) and the tables in `dbo`. That file is the install script. Every kind table has `installation_url`, `snapshot_at`, and `taken_by`. Trigger bodies live only in `dbo.trigger_code` inside database `airc`.

## Success

| id | metric | target | how measured | fail-when |
|----|--------|--------|--------------|-----------|
| S1 | Schema file | tables listed in the theme vision exist in the SQL install script | `pytest bob/tests/test_airc_schema.py` | a kind table or `trigger_code` is missing |

## Shape

Primary: service

LOCKED

## Testable

`pytest bob/tests/test_airc_schema.py` in CI. The test reads `bob/sql/airc/001_airc.sql`. Run that script on walrus.
