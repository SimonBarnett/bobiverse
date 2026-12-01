# FR-5: Reorder plan on higher-priority JSON webhook

**Target:** SimonBarnett/bobiverse  
**Theme:** Jeeves SQL gitjobs + pre-plan  
**Vision:** docs/feature-request-jeeves-sql-gitjobs-preplan-2026-11-30.md  
**Implements:** S3

## Goal

Higher-priority JSON update reorders the in-memory plan without GH resync.

## Deliverables

- Priority keys (critical / tip FIX / focus) re-sort plan on JSON update.
- Fixture-only CI.

## Shape

LOCKED

Primary: service

## Testable

CI: pytest assert order after priority JSON; fail-when only hourly refresh reorders.

## Depends-on

Depends-on: #<digest> (plus #<FR-1> when this is FR-2 or FR-3 only)

## Out of scope

Walrus machine pin; Jeeves SqlClient on offer path.
