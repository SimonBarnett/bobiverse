# Feature request: Jeeves offer webhooks

**Target repo:** SimonBarnett/bobiverse
**Date:** 2026-12-02
**Plan folder:** `plan/work/plan-20261202-204800`
**Index:** `docs/fr-index-jeeves-offer-webhooks-2026-12-02.md`

## Ultimate objective

The Bob ear says !bored when a seat starts and again after that seat finishes work, ircJeeves answers in under one second from three webhooks, one job is given once, DONE clears the offer, pool digests stop, and Jeeves announces a build only as Build {workflow} START, PASS, or FAIL. Tests that only exist to pin the old complex planner are removed.

## Gap against origin/main

Read on the C:\ai\bob remote-tracking origin/main at 284fd48abe71ad102e9f6750ca2acd5ef4586677, then this branch was cut from origin/main after fetch (d08177f8d).

- common/scripts/gitclaim.py still decides offers in-process: offer_to_idle_seats, offer_after_done, offer_focus_top, offer_top. There is no webhook whose only job is mark-offered, already-offered, next-job, or clear-on-DONE.
- Live webhook paths in the chair tests are /bob/v1/report, /bob/v1/digest, /bob/v1/git, /bob/v1/intake, /bob/v1/jira. None of those is the offer decision.
- CI announce text is "CI complete {owner/repo} {workflow} {conclusion}" (common/tests/test_quiet_git_announce.py). That is not Build {workflow} START|PASS|FAIL.
- Pool fields are still on the report path (cursor_pools in jeeves/tests/test_webhooks_no_secret.py).
- Closed neighbours, not this Goal: #10006 (webhook-first job DB), #10992 (SQL gitjobs plus pre-plan memory), #9882 (offer on worker ready; !bored was only a fallback). This pack replaces the #9882 trigger. #9773 is sparse CI for Ergo, a different theme.
- Semantic search of open issues on 2026-12-02 did not return an open feature-request whose Goal is these slices. File the children. Do not reopen the closed neighbours.

## Success

| id | metric | target | how measured | fail-when |
| --- | --- | --- | --- | --- |
| S1 | Pool digest posts | none | `python -m pytest -q jeeves/tests/test_fr_offer_webhooks_s1_pool_digest.py` | a pool-remaining digest line is still posted |
| S2 | Offer webhooks | one JSON decision each | `python -m pytest -q jeeves/tests/test_fr_offer_webhooks_s2_handlers.py` | handler walks the old offer planner or returns prose |
| S3 | !bored delegates | chair calls the three handlers | `python -m pytest -q jeeves/tests/test_fr_offer_webhooks_s3_delegate.py` | offered_to is decided only inside the chair loop, or a ready event assigns a job |
| S4 | !bored latency | under 1.0s | `python -m pytest -q jeeves/tests/test_fr_offer_webhooks_s4_bored_latency.py` | time.monotonic elapsed is >= 1.0s before the assign or empty reply |
| S5 | DONE clears offer | offered_to empty | `python -m pytest -q jeeves/tests/test_fr_offer_webhooks_s5_done_clears.py` | offered_to or already-offered stays set after DONE |
| S6 | Ear owns !bored | start and after work only | `python -m pytest -q bob/tests/test_fr_offer_webhooks_s6_ear_bored.py` | start or post-work emits no !bored, or ready assigns a job |
| S7 | Give once | same repo/task/id once | `python -m pytest -q jeeves/tests/test_fr_offer_webhooks_s7_give_once.py` | the same item is returned to a second !bored |
| S8 | Build announce | Build {workflow} START or PASS or FAIL | `python -m pytest -q jeeves/tests/test_fr_offer_webhooks_s8_build_announce.py` | any other CI text is announced, or START, PASS, or FAIL is missing |
| S9 | Pruned tests | suite matches the simple rules | `python -m pytest -q jeeves/tests common/tests --collect-only` | a test still requires offer-on-ready, a pool digest post, CI complete prose, or a second give of the same item |

LOCKED

## Shape

Primary: service

LOCKED

## Stack

Keep the current chair: Python jeeves.exe, BobCallback HTTP on 127.0.0.1:7700, pytest under jeeves/tests/, common/tests/, and bob/tests/ for the ear. No new service, database, or public URL. OpenCode and Copilot publishers stay as they are.

## Architecture

The Bob ear is the only sender of !bored: once when the seat starts, and once after the seat finishes work. The chair answers !bored and does not offer on ready. Next job is a webhook read of rows that are not already given. Marking is the only way a job becomes given, and that mark refuses a second give. Clearing on DONE is what makes that same item offerable again. Build IRC lines are only START, PASS, and FAIL. Tests that pin the old planner, pool posts, or CI chatter are deleted in the prune slice.

Offer path from ear to webhook:

```mermaid
sequenceDiagram
  participant Ear as BobEar
  participant Chair as ircJeeves
  participant Hook as BobCallback
  Ear->>Chair: !bored at start
  Chair->>Hook: GET already offered
  Chair->>Hook: GET next job
  Chair->>Hook: POST mark offered
  Chair->>Ear: one assign line
  Ear->>Chair: DONE
  Chair->>Hook: POST clear offered
  Ear->>Chair: !bored after work
```
