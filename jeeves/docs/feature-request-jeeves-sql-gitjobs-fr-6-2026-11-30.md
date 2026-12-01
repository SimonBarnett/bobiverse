# FR-6: Kill unbudgeted GH on bored/assign

**Target:** SimonBarnett/bobiverse  
**Theme:** Jeeves SQL gitjobs + pre-plan  
**Vision:** docs/feature-request-jeeves-sql-gitjobs-preplan-2026-11-30.md  
**Implements:** S2, S8

## Goal

Bored/assign trust JSON/SQL stamps only; no unbudgeted urlopen.

## Deliverables

- Gate depends_issue_*, ensure_fr_queue_body, closed/twin checkers behind stamps.
- Align with github_api_budget pause.

## Shape

LOCKED

Primary: service

## Testable

CI: boom checkers on bored/assign; path counters; fail-when urlopen on bored.

## Depends-on

Depends-on: #<digest> (plus #<FR-1> when this is FR-2 or FR-3 only)

## Out of scope

Walrus machine pin; Jeeves SqlClient on offer path.
