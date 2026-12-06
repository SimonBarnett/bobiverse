# Vision: gitjobs.Intake contract pin

Skill: visionary. Feature request on existing repo `SimonBarnett/bobiverse`.

Depends-on: (none)

## Objective

`gitjobs.Intake` on schema 17 is the only intake table, and a CI test fails if that contract disappears.

LOCKED

## Success

| id | metric | target | how measured | fail-when |
|----|--------|--------|--------------|-----------|
| S1 | Intake table contract | Schema version 17 and `jeeves/sql/gitjobs/017_intake.sql` define `gitjobs.Intake` with TitleKey, IssueNumber, State, and PayloadJson | `pytest common/tests/test_fr_intake_gitjobs_schema.py` | A second Intake table is added, or those columns are missing from 017 |

LOCKED

## Shape

Primary: service

LOCKED

## Stack

Default: gitjobs on SQL Server, SQLite mirror in `common/scripts/gitjobs_store.py`.

Why: schema 17 is already on `origin/main` (`017_intake.sql`, commit 9435d97fa).

Why-not: a new 018 table would fork intake rows.

LOCKED

## Architecture

The request path already upserts a row. This slice only pins the table contract. It does not post to GitHub.

Caption: schema pin reads the existing migration and does not open a second table.
```mermaid
flowchart TD
  testPin[pytest schema pin]
  sql017[017_intake.sql]
  tableIntake[gitjobs.Intake]
  testPin --> sql017
  sql017 --> tableIntake
```

LOCKED

## Screens

No product UI. Stubs: `jeeves/docs/mocks/intake-gitjobs-poster/`.

| id | file | state |
|----|------|-------|
| M1 | jeeves/docs/mocks/intake-gitjobs-poster/home.html | primary |
| M2 | jeeves/docs/mocks/intake-gitjobs-poster/empty.html | empty |
| M3 | jeeves/docs/mocks/intake-gitjobs-poster/error.html | error |

## LOCKED

- Shape service
- Schema 17 contract above
- Do not create a second Intake table

## UNKNOWN

- Whether walrus has applied version 17 (that is the install child)
