# Feature request: Jeeves SQL gitjobs + pre-plan offerable memory

**Target repo:** SimonBarnett/bobiverse  
**Index:** docs/fr-index-jeeves-sql-gitjobs-preplan-2026-11-30.md  
**Mocks:** docs/mocks/jeeves-sql-gitjobs-preplan/  
**Related:** Digests #10006 (webhook-first job DB) — this theme **supersedes** its stack line "on-disk queue.json + no new SQL". Persistence is walrus MSSQL; Jeeves offer path stays JSON-only.

## Ultimate objective

Git webhooks and ~hourly refresh write **walrus MSSQL gitjobs**. BobCallback projects SQL into the **JSON** report/queue shape. ircJeeves builds an **in-memory offerable plan** from that JSON **before** any seat says !bored, may reorder on higher-priority JSON, and never opens SQL for offers. Cloud seats are per-task ephemeral; all chair self-MRB gates are removed. Theme FRs stay **unpinned** (no require_machine: walrus).

## Success

| id | metric | target | how measured | fail-when |
|----|--------|--------|--------------|-----------|
| S1 | Pre-plan before bored | Plan reflects JSON before next !bored | pytest fixture JSON → assert plan; boom GH | Plan only inside bored + live GH |
| S2 | Bored/assign GH | 0 urlopen when hooks healthy + plan fresh | boom checkers in jeeves/tests | Network on bored Depends-on/body |
| S3 | Reorder | Higher-priority JSON reorders without GH resync | pytest order assert | Only hourly refresh reorders |
| S4 | SQL behind JSON | JSON unaccepted/offerable projected from SQL; no queue.json SoT | publisher pytest + migrate CI | Bored reads queue.json file |
| S5 | Jeeves ≠ SQL | Offer/assign have no DB connection | arch/pytest without SQL | sql driver on offer path |
| S6 | No pin | Digest + children unpinned | issue label/body audit | require_machine: walrus / needs-walrus |
| S7 | No self-MRB | Self-MRB / inherit / ledger-touch MRB blocks gone; UAT ledger self-touch kept | pytest + monitor | ledger_blocks refuses author MRB |
| S8 | Steady REST | ~hourly ETag only when hooks healthy | path counters / !status | Per-minute polls resume |

## Shape

LOCKED

Primary: service

## Stack

- Walrus **MSSQL** gitjobs (persistence; fleet-readable; no machine pin)
- common/scripts/bobcallback.py / bobreport.py — webhook apply + SQL writers + JSON projection
- common/scripts/gitclaim.py / irc_agent.py — JSON → memory plan; !bored / !assign offline
- common/scripts/chair_health.py / github_api_budget.py — hourly drift + pause
- Retire: queue.json as source of truth

## Architecture

Caption: SQL stores; JSON is what Jeeves reads; memory is ready before bored.

```mermaid
flowchart TB
  GH[GitHub] -->|POST /bob/v1/git JSON| CB[BobCallback]
  Hourly[Hourly refresh] --> SQL[(walrus MSSQL gitjobs)]
  CB -->|upsert| SQL
  SQL -->|project| JSON[JSON report / queue shape]
  JSON -->|ingest| Jeeves[ircJeeves service memory plan]
  Bored["!bored / !assign"] -->|memory only| Jeeves
```

Caption: GANTT — arrows only when later CI cannot run until earlier closes (plan-queue-gantt).

`
digest D (fr-digest + hold)
   |
   +-----> FR-1 schema
   |          +-----> FR-2 writers
   |          +-----> FR-3 JSON project
   +-----> FR-4 memory plan
   +-----> FR-5 reorder
   +-----> FR-6 no GH on bored
   +-----> FR-7 scrap self-MRB
   +-----> FR-8 docs/skills
`

## Gap vs current tree

- queue.json + offer-precompute.json (FR #3205) are file SoT / weak precompute; bored still dials GH via Depends-on hydrate.
- #10006 children target offline stamps on queue.json — retarget persistence to SQL; chair remains JSON consumer.
- Ledger-touch MRB FR blocks removed (#10999 / #11100); UAT self-touch and giveup/fr_done holds remain.

## Out of scope

Changing GitHub 5000/h limit; pinning theme work to walrus; ircJeeves SqlClient on offer path; dual SoT with queue.json.

## Anti-omnibus children

See index. File-all under held digest; children Depends-on: #<digest> plus only FR-2/FR-3 → FR-1.
