# Feature request: FR-I Give a job once

**Target repo:** SimonBarnett/bobiverse
**Theme:** `docs/feature-request-jeeves-offer-webhooks-2026-12-02.md`
**Index:** `docs/fr-index-jeeves-offer-webhooks-2026-12-02.md`

## Ultimate objective

The same repo, task, and id cannot be given twice until DONE clears it.

## Success

| id | metric | target | how measured | fail-when |
| --- | --- | --- | --- | --- |
| S7 | Give once | one give | `python -m pytest -q jeeves/tests/test_fr_offer_webhooks_s7_give_once.py` | the same item is returned to a second !bored |

## Shape

Primary: service

LOCKED

## Stack

Python `jeeves.exe`, BobCallback on `127.0.0.1:7700`, pytest under `jeeves/tests/` and `common/tests/`. No new service.

## Architecture

Next-job refuses a row already marked offered. The mark refuses a second give. DONE is the only way it becomes offerable again.

One webhook or one ear path. The chair does not re-plan the queue in-process for this slice.

```mermaid
flowchart LR
  Ear[BobEar] --> Chair[ircJeeves]
  Chair --> Hook[BobCallback]
  Hook --> Row[One JSON decision]
```
