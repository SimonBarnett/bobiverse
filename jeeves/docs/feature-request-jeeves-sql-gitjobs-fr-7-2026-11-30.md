# FR-7: Scrap all self-MRB + cloud inherit

**Target:** SimonBarnett/bobiverse  
**Theme:** Jeeves SQL gitjobs + pre-plan  
**Vision:** docs/feature-request-jeeves-sql-gitjobs-preplan-2026-11-30.md  
**Implements:** S7

## Goal

Remove chair self-MRB including author_seat, ledger-touch offer blocks, PID inherit, desktop sticky worked-this.

## Deliverables

- Remove review_blocked_for_author / is_self_mrb offer refuses.
- Remove nick_inherits_dead_seat and related empty-offer self_mrb counts.
- Remove ``_ledger_blocks`` MRB/UAT ``touch`` refusal (FR #11105); giveup + ``fr_done`` stay.
- Hostile integrity via ephemeral instance + MRB skill, not nick gates.

## Shape

LOCKED

Primary: service

## Testable

CI: pytest author nick can be offered own MRB; inherit gone; update intervene_assign.

## Depends-on

Depends-on: #<digest> (plus #<FR-1> when this is FR-2 or FR-3 only)

## Out of scope

Walrus machine pin; Jeeves SqlClient on offer path.
