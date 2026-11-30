# FR-2: Git webhook + hourly writers → SQL

**Target:** SimonBarnett/bobiverse  
**Theme:** Jeeves SQL gitjobs + pre-plan  
**Vision:** docs/feature-request-jeeves-sql-gitjobs-preplan-2026-11-30.md  
**Implements:** S4, S8

## Goal

apply_git_webhook and hourly/gap refresh upsert gitjobs SQL.

## Deliverables

- bobcallback/bobreport/gitclaim write path → SQL upsert/close.
- Hourly resync writes SQL (drift insurance).
- Depends-on FR-1 schema.

## Shape

LOCKED

Primary: service

## Testable

CI: jeeves/tests or common/tests pytest webhook→SQL upsert with test DB/fixture; fail-when writers only touch queue.json.

## Depends-on

Depends-on: #<digest> (plus #<FR-1> when this is FR-2 or FR-3 only)

## Out of scope

Walrus machine pin; Jeeves SqlClient on offer path.
