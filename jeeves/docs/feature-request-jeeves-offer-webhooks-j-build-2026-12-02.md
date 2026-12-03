# Feature request: FR-J Build START PASS FAIL only

**Target repo:** SimonBarnett/bobiverse
**Theme:** `docs/feature-request-jeeves-offer-webhooks-2026-12-02.md`
**Index:** `docs/fr-index-jeeves-offer-webhooks-2026-12-02.md`

## Ultimate objective

Jeeves announces a build only as Build {workflow} START, PASS, or FAIL.

## Success

| id | metric | target | how measured | fail-when |
| --- | --- | --- | --- | --- |
| S8 | Build announce | three lines | `python -m pytest -q jeeves/tests/test_fr_offer_webhooks_s8_build_announce.py` | any other CI text is announced, or START, PASS, or FAIL is missing |

## Shape

Primary: service

LOCKED

## Stack

Python `jeeves.exe`, BobCallback on `127.0.0.1:7700`, pytest under `jeeves/tests/` and `common/tests/`. No new service.

## Architecture

A fixture start, pass, fail, and a non-terminal CI payload queue only those three lines. Step logs stay silent.

One webhook or one ear path. The chair does not re-plan the queue in-process for this slice.

```mermaid
flowchart LR
  Ear[BobEar] --> Chair[ircJeeves]
  Chair --> Hook[BobCallback]
  Hook --> Row[One JSON decision]
```
