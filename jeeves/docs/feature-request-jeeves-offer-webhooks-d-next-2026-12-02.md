# Feature request: FR-D Next job

**Target repo:** SimonBarnett/bobiverse
**Theme:** `docs/feature-request-jeeves-offer-webhooks-2026-12-02.md`
**Index:** `docs/fr-index-jeeves-offer-webhooks-2026-12-02.md`

## Ultimate objective

One GET returns the next job that is not already given, or empty.

## Success

| id | metric | target | how measured | fail-when |
| --- | --- | --- | --- | --- |
| S2 | Next job | one JSON body | `python -m pytest -q jeeves/tests/test_fr_offer_webhooks_s2_handlers.py` | the handler walks the old offer planner or returns prose |

## Shape

Primary: service

LOCKED

## Stack

Python `jeeves.exe`, BobCallback on `127.0.0.1:7700`, pytest under `jeeves/tests/` and `common/tests/`. No new service.

## Architecture

GET next-job reads rows that are not given. Review the current webhook rewrite and file only the remaining gap.

One webhook or one ear path. The chair does not re-plan the queue in-process for this slice.

```mermaid
flowchart LR
  Ear[BobEar] --> Chair[ircJeeves]
  Chair --> Hook[BobCallback]
  Hook --> Row[One JSON decision]
```
