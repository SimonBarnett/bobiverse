# Feature request: FR-E Chair delegates !bored

**Target repo:** SimonBarnett/bobiverse
**Theme:** `docs/feature-request-jeeves-offer-webhooks-2026-12-02.md`
**Index:** `docs/fr-index-jeeves-offer-webhooks-2026-12-02.md`

## Ultimate objective

ircJeeves answers !bored by calling mark, already-offered, and next-job, and does not decide offered_to itself.

## Success

| id | metric | target | how measured | fail-when |
| --- | --- | --- | --- | --- |
| S3 | !bored delegates | three handler calls | `python -m pytest -q jeeves/tests/test_fr_offer_webhooks_s3_delegate.py` | offered_to is decided only inside the chair loop, or ready assigns a job |

## Shape

Primary: service

LOCKED

## Stack

Python `jeeves.exe`, BobCallback on `127.0.0.1:7700`, pytest under `jeeves/tests/` and `common/tests/`. No new service.

## Architecture

The !bored path calls the three webhooks. A ready line assigns nothing.

One webhook or one ear path. The chair does not re-plan the queue in-process for this slice.

```mermaid
flowchart LR
  Ear[BobEar] --> Chair[ircJeeves]
  Chair --> Hook[BobCallback]
  Hook --> Row[One JSON decision]
```
