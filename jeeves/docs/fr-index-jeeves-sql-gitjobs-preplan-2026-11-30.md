# FR index: Jeeves SQL gitjobs + pre-plan (2026-11-30)

**Target:** SimonBarnett/bobiverse  
**Theme vision:** `docs/feature-request-jeeves-sql-gitjobs-preplan-2026-11-30.md`  
**Mocks:** `docs/mocks/jeeves-sql-gitjobs-preplan/`  
**GANTT:** arrows only FR-2→FR-1 and FR-3→FR-1; all others digest-only.

| Draft | Issue | Title | Depends-on |
|-------|-------|-------|------------|
| Digest | #10992 | Digest: Jeeves SQL gitjobs + pre-plan offerable memory | *(none)* |
| FR-1 | #10993 | Walrus gitjobs schema + connection doc (no pin) | #10992 |
| FR-2 | #10994 | Git webhook + hourly writers → SQL | #10992 #10993 |
| FR-3 | #10995 | Project SQL → JSON report/queue (replace queue.json) | #10992 #10993 |
| FR-4 | #10996 | Jeeves memory offerable plan from JSON before !bored | #10992 |
| FR-5 | #10997 | Reorder plan on higher-priority JSON webhook | #10992 |
| FR-6 | #10998 | Kill unbudgeted GH on bored/assign | #10992 |
| FR-7 | #10999 | Scrap all self-MRB + cloud inherit | #10992 |
| FR-8 | #11000 | Docs/skills: SQL, JSON-only Jeeves, ephemeral seats | #10992 |

Unhold the digest alone to release children.