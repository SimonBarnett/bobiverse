# FR index: intake rows in gitjobs, post every 2 minutes (2026-12-06)

**Target:** SimonBarnett/bobiverse
**Mocks:** `jeeves/docs/mocks/intake-gitjobs-poster/`
**GANTT:** FR-B, FR-C, and FR-D wait only on FR-A. They do not wait on each other.

| Draft | Issue | Title | Depends-on |
|-------|-------|-------|------------|
| Digest | (later) | Digest: intake rows in gitjobs, post every 2 minutes | (none) |
| FR-A | (later) | Pin gitjobs.Intake schema 17 contract | digest |
| FR-B | (later) | POST intake stores a row and returns before GitHub | digest, FR-A |
| FR-C | (later) | Dedup and post intake every 2 minutes | digest, FR-A |
| FR-D | (later) | Apply gitjobs.Intake on walrus | digest, FR-A |

Unhold the digest alone to release children.

`017_intake.sql` is already on origin/main (9435d97fa). FR-A pins that contract and must not add a second table. POST still calls GitHub on the request thread. `intake_poll.INTERVAL_S` is 60, not 120.
