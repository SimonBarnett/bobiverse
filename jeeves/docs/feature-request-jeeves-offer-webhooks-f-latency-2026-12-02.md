# Feature request: FR-F !bored under one second

**Target repo:** SimonBarnett/bobiverse
**Theme:** `docs/feature-request-jeeves-offer-webhooks-2026-12-02.md`
**Index:** `docs/fr-index-jeeves-offer-webhooks-2026-12-02.md`

## Ultimate objective

The !bored reply is produced in under one second on a fixture queue.

## Success

| id | metric | target | how measured | fail-when |
| --- | --- | --- | --- | --- |
| S4 | !bored latency | under 1.0s | `python -m pytest -q jeeves/tests/test_fr_offer_webhooks_s4_bored_latency.py` | time.monotonic elapsed is >= 1.0s |

## Shape

Primary: service

LOCKED

## Stack

Python `jeeves.exe`, BobCallback on `127.0.0.1:7700`, pytest under `jeeves/tests/` and `common/tests/`. No new service.

## Architecture

Clock only the handler. The three webhook calls stay in-process. A GitHub or SQL call inside that path fails the test.

One webhook or one ear path. The chair does not re-plan the queue in-process for this slice.

```mermaid
flowchart LR
  Ear[BobEar] --> Chair[ircJeeves]
  Chair --> Hook[BobCallback]
  Hook --> Row[One JSON decision]
```
