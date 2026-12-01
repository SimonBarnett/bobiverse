# FR-4: Jeeves memory offerable plan from JSON before !bored

**Target:** SimonBarnett/bobiverse  
**Theme:** Jeeves SQL gitjobs + pre-plan  
**Vision:** docs/feature-request-jeeves-sql-gitjobs-preplan-2026-11-30.md  
**Implements:** S1, S2, S5

## Goal

In-process offerable plan built from JSON before !bored; zero GH when fresh.

## Deliverables

- Rebuild plan on JSON ingest / chair start.
- offer_focus_top / bored_gate read plan.
- No SqlClient on offer path (JSON fixtures in unit tests).

## Shape

LOCKED

Primary: service

## Testable

CI: jeeves/tests/test_*_offer_preplan*.py fixture JSON → plan; boom GH never dials.

## Depends-on

Depends-on: #<digest> (plus #<FR-1> when this is FR-2 or FR-3 only)

## Out of scope

Walrus machine pin; Jeeves SqlClient on offer path.
