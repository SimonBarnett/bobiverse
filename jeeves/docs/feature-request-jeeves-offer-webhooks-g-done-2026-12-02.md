# Feature request: FR-G DONE clears the offer

**Target repo:** SimonBarnett/bobiverse
**Theme:** `docs/feature-request-jeeves-offer-webhooks-2026-12-02.md`
**Index:** `docs/fr-index-jeeves-offer-webhooks-2026-12-02.md`

## Ultimate objective

DONE clears offered_to for that job. NACK and GIVEUP are out of this slice.

## Success

| id | metric | target | how measured | fail-when |
| --- | --- | --- | --- | --- |
| S5 | DONE clears offer | offered_to empty | `python -m pytest -q jeeves/tests/test_fr_offer_webhooks_s5_done_clears.py` | offered_to or already-offered stays set after DONE |

## Shape

Primary: service

LOCKED

## Stack

Python `jeeves.exe`, BobCallback on `127.0.0.1:7700`, pytest under `jeeves/tests/` and `common/tests/`. No new service.

## Architecture

One clear-offer webhook. The fixture row was offered, then DONE.

One webhook or one ear path. The chair does not re-plan the queue in-process for this slice.

```mermaid
flowchart LR
  Ear[BobEar] --> Chair[ircJeeves]
  Chair --> Hook[BobCallback]
  Hook --> Row[One JSON decision]
```
