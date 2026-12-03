# Feature request: FR-C Seat already offered

**Target repo:** SimonBarnett/bobiverse
**Theme:** `docs/feature-request-jeeves-offer-webhooks-2026-12-02.md`
**Index:** `docs/fr-index-jeeves-offer-webhooks-2026-12-02.md`

## Ultimate objective

One GET reports whether this seat already has an offer.

## Success

| id | metric | target | how measured | fail-when |
| --- | --- | --- | --- | --- |
| S2 | Already offered | one JSON body | `python -m pytest -q jeeves/tests/test_fr_offer_webhooks_s2_handlers.py` | the handler walks the old offer planner or returns prose |

## Shape

Primary: service

LOCKED

## Stack

Python `jeeves.exe`, BobCallback on `127.0.0.1:7700`, pytest under `jeeves/tests/` and `common/tests/`. No new service.

## Architecture

GET already-offered reads the mark from FR-B. It does not choose the next job.

One webhook or one ear path. The chair does not re-plan the queue in-process for this slice.

```mermaid
flowchart LR
  Ear[BobEar] --> Chair[ircJeeves]
  Chair --> Hook[BobCallback]
  Hook --> Row[One JSON decision]
```
