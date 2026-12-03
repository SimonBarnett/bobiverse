# Feature request: FR-K Prune tests to the simple rules

**Target repo:** SimonBarnett/bobiverse
**Theme:** `docs/feature-request-jeeves-offer-webhooks-2026-12-02.md`
**Index:** `docs/fr-index-jeeves-offer-webhooks-2026-12-02.md`

## Ultimate objective

Jeeves and common tests that exist only to pin the old complex offer planner, pool digest posts, CI complete chatter, ready-triggered offers, or a second give are removed. Tests that pin S1-S8 stay.

## Success

| id | metric | target | how measured | fail-when |
| --- | --- | --- | --- | --- |
| S9 | Pruned tests | no old pins | `python -m pytest -q jeeves/tests common/tests --collect-only` | a test still requires offer-on-ready, a pool digest post, CI complete prose, or a second give |

## Shape

Primary: service

LOCKED

## Stack

Python `jeeves.exe`, BobCallback on `127.0.0.1:7700`, pytest under `jeeves/tests/` and `common/tests/`. No new service.

## Architecture

Delete or rewrite the old assertions after the replacement pins exist. Do not leave both the old planner test and the new webhook test claiming opposite behaviour.

One webhook or one ear path. The chair does not re-plan the queue in-process for this slice.

```mermaid
flowchart LR
  Ear[BobEar] --> Chair[ircJeeves]
  Chair --> Hook[BobCallback]
  Hook --> Row[One JSON decision]
```
