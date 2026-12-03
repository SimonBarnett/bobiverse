# Feature request: FR-B Mark a job for a seat

**Target repo:** SimonBarnett/bobiverse
**Theme:** `docs/feature-request-jeeves-offer-webhooks-2026-12-02.md`
**Index:** `docs/fr-index-jeeves-offer-webhooks-2026-12-02.md`

## Ultimate objective

One POST marks one job given to one seat and returns one JSON result.

## Success

| id | metric | target | how measured | fail-when |
| --- | --- | --- | --- | --- |
| S2 | Mark offered | one JSON body | `python -m pytest -q jeeves/tests/test_fr_offer_webhooks_s2_handlers.py` | the handler walks the old offer planner or returns prose |

## Shape

Primary: service

LOCKED

## Stack

Python `jeeves.exe`, BobCallback on `127.0.0.1:7700`, pytest under `jeeves/tests/` and `common/tests/`. No new service.

## Architecture

POST mark-offered is the single writer of offered_to for that repo, task, and id.

One webhook or one ear path. The chair does not re-plan the queue in-process for this slice.

```mermaid
flowchart LR
  Ear[BobEar] --> Chair[ircJeeves]
  Chair --> Hook[BobCallback]
  Hook --> Row[One JSON decision]
```
