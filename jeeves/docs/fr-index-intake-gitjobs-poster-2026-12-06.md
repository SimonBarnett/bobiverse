# FR index: intake rows in gitjobs, post every 2 minutes (2026-12-06)

**Target:** SimonBarnett/bobiverse
**Mocks:** `jeeves/docs/mocks/intake-gitjobs-poster/`
**GANTT:** FR-B, FR-C, and FR-D wait only on FR-A. They do not wait on each other.

| Draft | Issue | Title | Depends-on |
|-------|-------|-------|------------|
| Digest | #13603 | Digest: intake rows in gitjobs, post every 2 minutes | (none) |
| FR-A | #13604 | Pin gitjobs.Intake schema 17 contract | #13603 |
| FR-B | #13605 | POST intake stores a row and returns before GitHub | #13603 #13604 |
| FR-C | #13606 | Dedup and post intake every 2 minutes | #13603 #13604 |
| FR-D | #13607 | Apply gitjobs.Intake on walrus | #13603 #13604 |

Unhold the digest alone to release children.

`017_intake.sql` is already on origin/main (9435d97fa). FR-A pins that contract and must not add a second table. POST still calls GitHub on the request thread. `intake_poll.INTERVAL_S` is 60, not 120.
