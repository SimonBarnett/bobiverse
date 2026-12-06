# Vision: POST intake stores a row and returns

Skill: visionary. Feature request on existing repo `SimonBarnett/bobiverse`.

Depends-on: (none)

## Objective

`POST /bob/v1/intake` inserts one pending gitjobs row and returns before any GitHub call.

LOCKED

## Success

| id | metric | target | how measured | fail-when |
|----|--------|--------|--------------|-----------|
| S1 | POST does not call GitHub | One pending row, HTTP response before `create_issue` | `pytest common/tests/test_fr_intake_gitjobs_post.py` | The request blocks on `gh`, or returns with no stored row |

LOCKED

## Shape

Primary: service

LOCKED

## Stack

Default: Python `common/scripts/intake.py` plus `intake_gitjobs.py` on the chair.

Why: `file_submission` already upserts the row, then calls `filer.create_issue` on the request thread.

Why-not: leaving create on the request keeps the rate-limit stall this brief removes.

LOCKED

## Architecture

Caption: POST writes gitjobs and returns; GitHub stays on the scheduler.
```mermaid
flowchart TD
  client[Client]
  intake[Intake]
  gitjobs[gitjobs.Intake]
  client --> intake
  intake --> gitjobs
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
- S1 above

## UNKNOWN

- none
