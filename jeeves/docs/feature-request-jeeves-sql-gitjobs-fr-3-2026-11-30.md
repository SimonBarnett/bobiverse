# FR-3: Project SQL → JSON report/queue (replace queue.json SoT)

**Target:** SimonBarnett/bobiverse  
**Theme:** Jeeves SQL gitjobs + pre-plan  
**Vision:** docs/feature-request-jeeves-sql-gitjobs-preplan-2026-11-30.md  
**Implements:** S4, S5

## Goal

JSON report/queue shape is projected from SQL; queue.json is not SoT.

## Deliverables

- Publisher builds unaccepted/offerable JSON from SQL (seed OK in tests).
- Cut bored/assign away from queue.json file SoT.
- Depends-on FR-1; does not wait on FR-2 if seeded.

## Shape

LOCKED

Primary: service

## Testable

CI: pytest seed SQL → JSON shape assert; fail-when offer path opens queue.json as SoT.

## Depends-on

Depends-on: #<digest> (plus #<FR-1> when this is FR-2 or FR-3 only)

## Out of scope

Walrus machine pin; Jeeves SqlClient on offer path.
