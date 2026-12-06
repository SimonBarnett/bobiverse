# Vision: dedup and post intake every 2 minutes

Skill: visionary. Feature request on existing repo `SimonBarnett/bobiverse`.

Depends-on: (none)

## Objective

Every 2 minutes the scheduler matches a stripped title, comments or files on GitHub, and writes the issue id back.

LOCKED

## Success

| id | metric | target | how measured | fail-when |
|----|--------|--------|--------------|-----------|
| S1 | Scheduler interval | 120 seconds | `pytest common/tests/test_fr_intake_gitjobs_schedule.py` | Interval is not 120 seconds, or a due run skips a pending row |
| S2 | Title match | Machine name and digits removed; match comments and stores that issue id; no match files once and stores the new id | `pytest common/tests/test_fr_intake_gitjobs_schedule.py` | A matching title files a second issue, or the row never records the GitHub id |

LOCKED

## Shape

Primary: service

LOCKED

## Stack

Default: `common/scripts/intake_poll.py` (`INTERVAL_S` is 60 today) and `intake_gitjobs.intake_title_key`.

Why: title stripping already exists; GitHub create still runs inside `file_submission`, and the poll only stamps numbers.

Why-not: a 60 second poll that does not create or comment does not meet S2.

LOCKED

## Architecture

Caption: every 2 minutes the scheduler claims pending rows and writes the GitHub issue id back.
```mermaid
flowchart TD
  scheduler[Scheduler 120s]
  gitjobs[gitjobs.Intake]
  github[GitHub]
  scheduler --> gitjobs
  scheduler --> github
  github --> gitjobs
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
- Interval 120 seconds
- One GitHub issue per stripped title in a run

## UNKNOWN

- none
