# FR-1: Walrus gitjobs schema + connection doc (no pin)

**Target:** SimonBarnett/bobiverse  
**Theme:** Jeeves SQL gitjobs + pre-plan  
**Vision:** docs/feature-request-jeeves-sql-gitjobs-preplan-2026-11-30.md  
**Implements:** S4, S6

## Goal

Create MSSQL gitjobs schema on walrus and document fleet-readable connection. No require_machine pin.

## Deliverables

- Schema/migrate script for jobs (unaccepted/accepted/done or equivalent).
- Connection doc for chair writers and optional seat/tool readers.
- CAST IRON: no needs-walrus / require_machine on theme issues.

## Shape

LOCKED

Primary: service

## Testable

CI: pytest schema smoke or migrate dry-run job named in PR; fail-when no CI command.

## Depends-on

Depends-on: #<digest> (plus #<FR-1> when this is FR-2 or FR-3 only)

## Out of scope

Walrus machine pin; Jeeves SqlClient on offer path.
