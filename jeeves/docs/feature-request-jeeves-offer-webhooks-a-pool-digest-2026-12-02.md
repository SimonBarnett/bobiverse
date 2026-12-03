# Feature request: FR-A Stop pool digest posts

**Target repo:** SimonBarnett/bobiverse
**Theme:** `docs/feature-request-jeeves-offer-webhooks-2026-12-02.md`
**Index:** `docs/fr-index-jeeves-offer-webhooks-2026-12-02.md`

## Ultimate objective

Pool-remaining digest lines are not posted. OpenCode and Copilot publishers are not changed.

## Success

| id | metric | target | how measured | fail-when |
| --- | --- | --- | --- | --- |
| S1 | Pool digest posts | none | `python -m pytest -q jeeves/tests/test_fr_offer_webhooks_s1_pool_digest.py` | a pool-remaining digest line is still posted |

## Shape

Primary: service

LOCKED

## Stack

Python `jeeves.exe`, BobCallback on `127.0.0.1:7700`, pytest under `jeeves/tests/` and `common/tests/`. No new service.

## Architecture

Delete or bypass the pool-digest post on the chair or report cycle. Do not edit OpenCode or Copilot publishers.

One webhook or one ear path. The chair does not re-plan the queue in-process for this slice.

```mermaid
flowchart LR
  Ear[BobEar] --> Chair[ircJeeves]
  Chair --> Hook[BobCallback]
  Hook --> Row[One JSON decision]
```
