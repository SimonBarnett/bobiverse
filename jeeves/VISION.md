# Vision: jeeves (chair)

Product folder: `jeeves/` in `SimonBarnett/bobiverse`. Fleet umbrella: `common/docs/vision.md`.
This file is the **jeeves-product** vision for MRB/UAT vision-first judgement (FR #5090; bob parity FR #1615; airc parity FR #4158).

## Objective

The Ergo host runs a maintained **ircJeeves** chair so fleet shops get FR/MRB/UAT offers on `#{machine}` without token spend, secret leakage, or stranded queues after seat recycle / GIVEUP / needs_human.

LOCKED

## Success

| id | metric | target | how measured | fail-when |
|----|--------|--------|--------------|-----------|
| S1 | Chair present | `ircJeeves` Running; nick `Jeeves` on `#bobiverse` + shop channels | `Get-Service ircJeeves`; chair log JOIN / cmd-trace | Service stopped or shops silent |
| S2 | Auto-offer feeds idle seats | `!bored` / done-offer / idle feed hand the next in-focus unaccepted row when gates allow | `offer_focus_top` / `jeeves/tests` chair focus; live `!status` unaccepted > 0 with idle seats | Idle seats hear `nothing queued` while ungated unaccepted rows exist |
| S3 | Give-up is exact-seat | GIVEUP/NACK `giveup_seats` + per-seat `cooldown_until` match the canonical seat nick only; a recycled fresh nick on the same machine can be auto-offered a non-`needs_human` row the dead predecessor gave up (same as `!assign`) | FR #5088; `test_fr5088_recycle_giveup_exact_nick.py`; `nick_inherits_dead_seat` absent (FR #10999) | Recycled nick blocked on `!bored` solely because a dead same-machine nick is in `giveup_seats` |
| S4 | needs_human global auto-offer block | Once `needs_human` is stamped, auto-offer blocks every seat; only explicit `!assign` may hand the row out | FR #4336; `row_needs_human`; `test_fr4336_needs_human_recycle.py` | Auto-offer loops recycled nicks past `needs_human`; or other seats never blocked after stamp |
| S5 | CAST IRON harvest | Every gap/skill filed same turn via intake | `Report-BobiverseIntakeIssue.ps1`; jeeves skills / AGENTS lead with harvest rule | Findings left unfiled |
| S6 | No chair self-MRB gate | Otherwise-eligible author, same-machine, or recycled seat may receive its own MRB via auto-offer and `!assign`; self-MRB / self-UAT refusal is worker skill duty (FR #10999 / #11105) | `test_fr10999_scrap_self_mrb.py`; `test_fr11105_ledger_touch_offerable.py` | Author-seat, sibling, or PID alone causes chair refusal |

LOCKED

## Shape

Primary (one): service

Hybrid note: Windows service **ircJeeves** (optional frozen `jeeves.exe`) is the product; BobCallback webhooks (:7700), monitor scripts, and the existing appliance status page are chair companions. Ergo **BobIrcd** is a separate service on the same host.

LOCKED

## Stack

Default: Python `gitclaim` / chair agent (`irc_agent` chair mode), PowerShell install/start, NSSM `ircJeeves`, WiX jeeves MSI, private Ergo `irc.ntsa.uk`, IIS webhook front for `/bob/v1/*`.

Why: Matches live fleet install trees under `<ai root>\jeeves` and the composed flat runtime.

Why-not: LLM chair or public Libera --- shops, digests, and intake are Ergo + deterministic Jeeves.

LOCKED

## Architecture

```
Workers (#{machine})
  !bored / ACK / DONE / NACK / GIVEUP
       |
       v
ircJeeves (chair)
  ├─ nick Jeeves; +o on #bobiverse; silent assign on shops
  ├─ queue.json (unaccepted / accepted / done) + seat-ledger
  ├─ offer_focus_top / assign_row / gitclaim gates
  │    ├─ optional fuel-chain (FR #5317; each stage off by default; never load-bearing)
  │    ├─ focus / ignore / require_machine
  │    ├─ exact-seat giveup_seats + cooldown (FR #5088)
  │    ├─ needs_human global auto-offer block (FR #4336); !assign may still hand out
  │    ├─ no chair author/sibling/PID self-review gate (FR #10999); worker MRB skill owns self-MRB and self-merge refusal (NACK/GIVEUP)
  │    ├─ durable ledger: cycle touch audit-only (FR #11105); giveup + fr_done holds stay (FR #10999)
  │    └─ repo UAT needs_human only when every live seat is giveup-blocked --- not touch alone (FR #2939 / #11105)
  ├─ !register / !recycle / !resync / !status / !assign (ops matrix)
  └─ never touch Ergo config as hotpatch of ircJeeves alone

BobCallback (:7700)
  ├─ /bob/v1/git|intake|report|digest|jira|hours  (IIS TLS)
  └─ static IIS www (jeeves/www/irc-ntsa) --- bob.ntsa.uk front-page webhook/API docs (FR #6453)

Appliance settings (FR #6436 + #6440 HTTP + #6441 auth + #6442 migrate + #6443 restart/status)
  ├─ common/scripts/jeeves_settings.py --- schema, LAN, migrate/apply, restart-when-idle, status
  ├─ common/scripts/jeeves_settings_auth.py --- AD/CredMan + sessions; api_*_authed
  └─ common/scripts/jeeves_settings_http.py --- loopback upstream for /jeeves (FR #7412); off by default

MONITORING agent (jeeves CWD)
  └─ Invoke-JeevesMonitorCheck* --- report via intake; may keep-queue-moving commands (FR #8827); never Ergo/merge/UAT
     CAST IRON FR #9627: every intervention owes a same-turn ircJeeves product FR (deterministic chair)
```

Trust: no secrets in filings/logs; GitHub token / DPAPI / NickServ stay in chair home. Hotpatch restarts **ircJeeves** only; never touch Ergo / `BobIrcd`. `!recycle jeeves` restarts ircJeeves only.

LOCKED

## Screens

Operator surfaces today: IRC commands, chair logs, webhook health, and the MONITORING agent. FR #6436 locks an **internal-only appliance settings foundation** (schema + LAN gate + secret-safe API helpers + docs for jeeves.ntsa.uk); FR #6440 binds the LAN HTTP schema UI (off by default); FR #6441 locks AD/CredMan auth + sessions; FR #6451 wires LAN HTTP login/cookie/Bearer; FR #6442 migrates NSSM env into appliance-settings.json and applies file settings on start; FR #6443 adds restart-when-idle (ircJeeves only) + read-only status. FR #6453 locks **static** webhook/API docs on the public IIS front-door bob.ntsa.uk (`jeeves/www/irc-ntsa`, linked from the bobiverse acme home page; not a product website). FR #7274 mounts a controlled public settings front door at https://bob.ntsa.uk/jeeves (cookie Path=/jeeves). FR #7412 makes that the sole operator UI: the settings process is a loopback upstream only (default front-door mode; LAN-root on :7701 returns 404); secrets stay set/unset only. Do not put the settings process itself on Cloudflare or irc.ntsa.uk. No deprecation brochure. FR #9627 CAST IRON: every MONITORING intervention files (or de-dups) an ircJeeves product FR the same turn.

| id | file | state |
|----|------|-------|
| (none) | --- | no design-uat mocks yet; foundation module only |

## LOCKED

- Product path `/bobiverse/jeeves`; install `<ai root>\jeeves`; service name `ircJeeves`
- Chair nick `Jeeves`; shops `#{machine}`; workers `{machine}-{pid}`
- Give-up / NACK exclusions are exact-seat only (FR #5088); recycled fresh nicks are not blocked by a dead predecessor on auto-offer
- `needs_human` blocks every seat for auto-offer (FR #4336); only `!assign` may hand it out
- FR #10999: chair does not self-block MRB/UAT authors or recycle PID inherit; stamps remain informational
- CAST IRON harvest + intake every session; never print secrets
- CAST IRON FR #9644: idle seats with ungated open FRs/PRs is FAIL (fingerprint idle_with_open_work + chair heal; sibling #9627)
- Hotpatch: never touch Ergo / `BobIrcd`; restart only `ircJeeves`
- MONITORING agent reports via intake and may keep-queue-moving commands (FR #8827); never Ergo/merge/UAT/VERSION
- CAST IRON FR #9627: every MONITORING / ops intervention owes a same-turn ircJeeves product FR (deterministic chair; FR #8827 is bridge-only; harvest without a linked FR fails closed)
- FR #6453 bob.ntsa.uk static webhook/API docs: IIS www under `jeeves/www/irc-ntsa` (Install-BobWebhooks sync); read-only HTML; no new write endpoints; not a product website
- FR #6436 appliance settings foundation: schema covers inventoried Jeeves-read settings (gap test); reject non-RFC1918 sources; secrets return only set/unset; validate + backup + audit + rollback; unused = no behaviour change (no server on import)
- FR #7274 public /jeeves front door: operator URL https://bob.ntsa.uk/jeeves vs LAN/loopback settings upstream; cookie Path=/jeeves; secrets stay set/unset; no Cloudflare for the settings process (IIS prefix only)
- FR #7412 sole UI https://bob.ntsa.uk/jeeves: front-door mode default when settings HTTP is enabled; direct :7701 LAN-root probes get 404; no deprecation brochure; optional `JEEVES_SETTINGS_ALLOW_LAN_ROOT=1` escape hatch only
- FR #6441 appliance auth: LAN + Windows/AD LogonUser or CredMan `Jeeves/ApplianceAdmin`; session token hashes only; authed get/put/rollback; never log/return passwords; unused = no server on import
- FR #6440 LAN HTTP settings UI: off by default; bind RFC1918/loopback only; schema-driven JSON/HTML via `jeeves_settings_http.py`
- FR #6442 NSSM migrate/apply: SCHEMA file-backed settings; `migrate_nssm_env_to_file` + `apply_file_settings` on `jeeves_main` start; env still overrides; secrets audited set/unset only

## UNKNOWN

- FR #6451 LAN HTTP session wire: cookie/Bearer + /api/login; settings/status/restart use authed gates (landed)

- Exact digest ghost-nick TTL vs live_seat_nicks under heavy report lag beyond FR #5088 exact-seat give-up
- Repo UAT worker prefer-less-involved ordering vs touch-only equal seats (worker UAT skill; chair touch is audit-only per FR #11105 / FR-7)
