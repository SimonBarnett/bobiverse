# Vision: apply gitjobs.Intake on walrus

Skill: visionary. Feature request on existing repo `SimonBarnett/bobiverse`.

Depends-on: (none)

## Objective

The live gitjobs database on walrus has `gitjobs.Intake` after schema 17 is applied.

LOCKED

## Success

| id | metric | target | how measured | fail-when |
|----|--------|--------|--------------|-----------|
| S1 | Live table | `gitjobs.Intake` exists on walrus after apply | `sqlcmd` query `OBJECT_ID(N'gitjobs.Intake', N'U')` on the chair database, `require_machine` walrus | The query returns NULL after the apply |

LOCKED

## Shape

Primary: service

LOCKED

## Stack

Default: existing `jeeves/sql/gitjobs/017_intake.sql` applied with the chair's SQL client.

Why: the script is already on main. The operator reports the table is not in the database.

Why-not: this issue must not add portable product code. Coding stays on the schema, POST, and scheduler children.

LOCKED

## Architecture

Caption: walrus applies the existing script. No new table definition in this slice.
```mermaid
flowchart TD
  walrus[walrus chair]
  script017[017_intake.sql]
  tableIntake[gitjobs.Intake]
  walrus --> script017
  script017 --> tableIntake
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
- Machine pin walrus
- No portable coding in this issue

## UNKNOWN

- none
