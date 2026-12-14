# Bobiverse webhooks (Jeeves / digest host)
**FR #9826 CAST IRON:** when Jeeves is on IRC (ircJeeves Running / Start-Jeeves.ps1), local http://127.0.0.1:7700/bob/v1/report must return HTTP 200 in the same turn — heal BobCallback (optional W3SVC for the public front door); never Ergo/BobIrcd. Monitor check: webhooks_up_with_chair.

**FR #9836 CAST IRON (chair heal):** when `ircJeeves` is Stopped (StartType=Automatic / intended-up) or public `https://bob.ntsa.uk/bob/v1/report` returns 502/timeout while Ergo is up, health / `jeeves.exe --heal` / `webhooks_up_with_chair` must **same turn** `Start-Service ircJeeves`, restore BobCallback/:7700 + optional W3SVC, and probe **both** local `:7700` and public report before OK. EXIT 1 while chair Running and public report stays 502. Never touch Ergo/`BobIrcd`. Env: `BOB_HEALTH_AUTO` / `BOB_WEBHOOKS_UP_AUTO` (default on).

**FR #9864 CAST IRON (report soft-degrade):** GET `/bob/v1/report` must not hang forever on fleet-pools / merge-on-green / blocking fetch. Builder uses `BOB_REPORT_BUILD_BUDGET_S` (default 8s) and returns HTTP 200 with `degraded` / `degraded_parts` when enrichment overruns. GET `/bob/v1/digest` is a **fast last-good / lightweight** alias (IIS rewrite to backend digest, not a client 301 to report). Health / `webhooks_up_with_chair`: digest-ok XOR report-fail => EXIT 1 + fingerprint `webhook:digest_ok_report_hang` + same-turn BobCallback heal.

**FR #12313 CAST IRON (report-ok XOR digest-hang):** public GET `/bob/v1/report` HTTP 200 while public GET `/bob/v1/digest` times out or fails => EXIT 1 + fingerprint `webhook:report_ok_digest_hang` on **health** and **webhooks_up_with_chair**, including non-chair monitor hosts (FR #8579 overlay must not soft-pass). Same-turn BobCallback / W3SVC heal only; never Ergo/BobIrcd.

Default public base: `https://bob.ntsa.uk` (FR #5272 / FR #6142 / FR #6166). IRC host stays `irc.ntsa.uk` (TLS 6697); never use the IRC hostname for `/bob/v1/*` HTTP (Hours and all other HTTP examples below use `bob.ntsa.uk`). Local listener often `127.0.0.1:7700` (align IIS; do not bake `:19781`).

Auth: **report / intake / jira / hours need no password** (v0.1.16). Nothing to copy between machines for those routes. Protection is validation instead: body size caps (413), strict JSON/op schema (400), per-machine rate limits (429) on `POST /bob/v1/report`, `/bob/v1/git`, `POST|GET /bob/v1/jira`, and hours routes, GitHub hooks only for allow-listed owners (`BOB_GIT_OWNERS`, default `SimonBarnett`; 403 otherwise), and `POST /bob/v1/report` only from machine ids on the **roster Jeeves publishes** (`registered-machines.json`, mirrored from ChanServ by the chair; 403 otherwise). The receiver only reads that file - it never talks to ChanServ or IRC. A stray `X-Bob-Secret` header is ignored. **`POST /bob/v1/intake` is not rate limited** (FR #13604 / #13615): it never returns **429**; allow-list and schema gates still apply. `POST|GET /bob/v1/jira` and `POST|GET /bob/v1/hours` stay open with those per-route limits plus schema gates (hours also rejects obvious credential fields and never logs request bodies). GitHub filing for intake is paced by the BobWebhooks poll (**Intake (gitjobs)** below), not by HTTP 429 on POST.

**Git HMAC (FR #7467, optional):** when `BOB_GIT_WEBHOOK_SECRET_FILE` or `<BOB_CONFIG_DIR>/github-webhook.secret` exists, `POST /bob/v1/git` requires `X-Hub-Signature-256` (HMAC-SHA256 over the raw body). Invalid signatures always return **401**. `BOB_GIT_ALLOW_UNSIGNED=1` allows a *missing* signature only (migration). With no secret file the unsigned owner-gated contract is unchanged. Real 4xx bodies are compact JSON `{"ok":false,"error":"<fixed reason>"}`. Processing failures return **503** `{"error":"processing deferred"}` with `Retry-After` and keep the durable envelope pending.

## Paths

| Method | Path | Purpose |
|--------|------|---------|
| GET, HEAD | `/bob/v1/report` | Public fleet digest JSON (FR #9864: soft-degrade within `BOB_REPORT_BUILD_BUDGET_S`; may include `degraded` / `degraded_parts`). HEAD is the same status with an empty body. |
| GET, HEAD | `/bob/v1/digest` | Fast last-good / lightweight fleet JSON alias (FR #9864). IIS rewrites to backend digest (not a client 301 to report). HEAD is an empty body. |
| POST | `/bob/v1/report` | TipForm / status callback (`op`: merge\|delete-worker\|worker-remove\|shop-down); **no secret; machine must be on the Jeeves roster**. **`delete-worker` / `worker-remove`:** HTTP **204** when a digest row changed (including `workers_last_good` snapshot cleanup), **200** when unchanged (FR #9145 / #9042). |
| POST | `/bob/v1/git` | GitHub webhook. Existing repo hooks stay on this path. BobCallback writes `gitjobs.Repo` and `gitjobs.Job` from `repository`, `issues`, and `pull_request`, and still updates the digest queue. |
| GET, HEAD, PUT, PATCH, POST, DELETE | `/gitlocal` | Gitjobs rows. Identity is bucket, repo, task, and issue id. Docs: https://bob.ntsa.uk/docs/webhooks/gitlocal.html |
| GET, HEAD | `/gitlocal/work` | Sorted hand-out list (focus, task kind, dependencies). |
| GET, HEAD, POST, PATCH, DELETE | `/gitlocal/notes` | Agent notes. POST needs repo, author, and body. |
| POST | `/bob/v1/intake` | Harvest/intake (`kind`: issue\|fr\|skill\|harvest); **`repo` required** (`owner/name`) — **open, no secret** — **not** `/bob/v1/harvest` |
| GET, HEAD | `/bob/v1/intake/{id}` | Intake receipt probe. HEAD is an empty body. |
| POST, GET, HEAD | `/bob/v1/jira` | Jira-style intake — **open, no secret**. HEAD is an empty body. |
| POST | `/bob/v1/airc/{kind}` | One Priority envelope (`procedure`, `form`, `interface`, `report`, `action`, `include`, `triggers`, `columns`, `steps`, `links`) into database `airc` on `walrus\BOB`. Rows need `installation_url`, `send_id`, `snapshot_at`, `taken_by`, plus kind keys. JSON `{"error":""}` accepts; non-empty `error` is at most 64 characters (HTTP **200** — inspect `error`). `stack` is rejected. No shared secret (FR #14731). Static HTML twin: `docs/webhooks/airc-procedure.html`; generator `common/scripts/bob_webhook_docs.py`. |
| POST | `/bob/v1/hours` | Create a work-time entry (open or closed); needs `idempotency_key` — **open, no secret** (FR #3450) |
| POST | `/bob/v1/hours/{id}/heartbeat\|close\|withdraw` | Heartbeat, close, or soft-withdraw an entry |
| GET, HEAD | `/bob/v1/hours?user=…&from=…&to=…` | List entries (Europe/London days); optional `agent`/`customer`/`project`/`ticket`/`status`. HEAD is an empty body. |
| GET, HEAD | `/bob/v1/hours/summary?user=…&date=…` | Day totals: raw + de-overlapped minutes, overlaps. HEAD is an empty body. |
| GET, HEAD | `/bob/v1/hours/export?user=…&format=csv\|json` | Export entries. HEAD is an empty body. |
| GET, HEAD | `/bob/v1/builds` | Build catalog JSON array from digest-home `builds-catalog.json` (FR #8490); **open read, no secret**. HEAD is an empty body. |
| PUT | `/bob/v1/builds` | Replace whole catalog array — peer allow-list **`BOB_REPORT_ALLOW`** (FR #14212) |
| POST | `/bob/v1/builds` | Upsert one catalog row by `name` — **`BOB_REPORT_ALLOW`** |
| PATCH | `/bob/v1/builds` | Merge one existing row — **`BOB_REPORT_ALLOW`** |
| DELETE | `/bob/v1/builds` | Remove row by `name` — **`BOB_REPORT_ALLOW`** |
| GET, HEAD | `/bob/v1/models` | Fleet Weights JSON: nested `clis` plus `agents` selections, each with optional `mcps` (`plan-mcp`, `priority-mcp`, `bob-mcp`, `jeeves-mcp` booleans). **Open, no secret**. HEAD is an empty body. |
| PUT | `/bob/v1/models` | Persist Weights full replace, including each agent's `mcps` map. Agent `cli` is read-only (FR #8819). IIS `BobModelsWebhook` forwards GET\|HEAD\|POST\|PUT (FR #9273). |
| POST | `/bob/v1/models/refresh` | Rebuild the per-CLI catalog (chair listing or `source=weights-client`). Peer allow-list. |
| POST, DELETE | `/bob/v1/models` | **405.** Catalog writes are PUT. Refresh is `POST /bob/v1/models/refresh`. |
| PATCH | `/bob/v1/models` | **Not served.** Partial update is still coming (BOB-02). IIS does not forward PATCH. |
| GET, HEAD | `/bob/v1/gitcust` | Priority customer catalog. Each customer has `name`, `path`, and `tasks` (`kind` `sc`\|`so`\|`wbs`, free-text `title`, `path`). No top-level `tasks` array. A stored flat `tasks` list is folded under the customer on read. FR #9982. |
| POST, PUT, PATCH | `/bob/v1/gitcust` | Add a customer and/or task subfolder. Same JSON body. 202. Does not replace the catalog. Secret-free. FR #9982. Scanner (FR #9983) walks customer roots and SC/SO/WBS task folders; title comes from `title.txt` or the folder name and is never empty. Periodic catch-up `GITCUST_UPDATE_S` defaults to 3600 (minimum 60) and calls the same scanner (FR #9984). |
| GET, HEAD | `/bob/v1/ask/health` | Ask webhook liveness: `{"ok":true,"service":"ask"}` (FR #10032 / digest #10031). Open. HEAD is an empty body. Other verbs **405**. |
| POST | `/bob/v1/ask` | Accept an ask envelope (`sc`, `correlation_id`, optional `text`). Fail closed unless `sc` is in `BOB_ASK_ALLOWLIST` (FR #10033): missing or empty allowlist returns 403 `not_allowed`. Success **202** echoes `correlation_id` and does not echo `sc`. Secret-shaped JSON keys return 400 `secret_field`. Do not log the body. Other verbs **405**. |
| GET, HEAD | `/health` | Local BobCallback liveness (FR #1136): `ok`, `lock_age_s`, `last_digest_write`; **not** published on the IIS front-door. HEAD is an empty body. |

### Machine field `grok_account` (FR #6143)

`GET /bob/v1/report` and `POST /bob/v1/report` `op=merge` accept optional machine scalar `grok_account` (string or null). Ear-owned: omit keeps the stored value; null / `cleared: ["grok_account"]` removes it. Not filled from peer files. Never include credentials in the payload.

### Machine fields `cursor_account`, `cursor_account_user`, `cursor_account_source` (FR #7907)

`op=merge` accepts ear-owned scalars. `cursor_account` is a valid email or the literal `none` (a published value, not a clear). `cursor_account_user` is the Windows account leaf. `cursor_account_source` is only `api_key`, or null / `cleared: ["cursor_account_source"]` when the override is gone. Omit keeps the stored value. Invalid non-blank values are ignored. Not filled from peer files. Never include tokens or keys. An identity-only merge does not clear `model`.

### Machine field `opencode_account` (FR #6301 / FR #6312 / FR #6318)

Same semantics as `grok_account`: optional string label or null on `op=merge`; `GET` returns it; omit keeps the stored value; null / `cleared: ["opencode_account"]` removes it. Ear-owned (not peer-filled). Never holds API key material. OpenCode Go windows and Copilot live on digest `fleet_pools` (FR #7366); the hub drops per-machine copies. Ear paint contract (FR #6312 / #6318 / docs/mrb-6319): when neither a usable absolute `resetsAt` nor a usable relative `resetInSec` (go-zen layout) is available, paint `error: "reset unavailable"` with null `reset_label` and no invented `resets_at`. A valid `resetInSec` still yields countdown + `resets_at` even when `resetsAt` is absent. When both `resetInSec` and `resetsAt` are present, `resetInSec` wins (same order as `opencode_fuel._go_zen_meter_to_window`). A past absolute reset keeps `resets_at` and sets `reset_label` to null (countdown only while the reset is still in the future). Reporters should send the complete `opencode_windows` map on each merge - the hub replaces the stored map rather than deep-merging partial window rows.


Git hooks must target **`/bob/v1/git`**, never `/bob/v1/report`. **`New-BobGitWebhook.ps1`** registers that path; BobCallback applies digest-queue updates and gitjobs DB writes on the same URL (MRB #11443).

### FR #5170: webhook-first queue; Copilot virtual seat

Jeeves updates the job queue from `/bob/v1/git` deliveries (`issues`, `pull_request` including synchronize/closed, `pull_request_review`, `check_run`, `workflow_run`). `!resync` / hourly `github-resync` is the fallback (startup, webhook gap, delivery failure, safety interval). Required hook events include `pull_request_review`, `check_suite`, `check_run`, and `workflow_run` (`New-BobGitWebhook.ps1` / `copilot_dispatch.ensure_repo_webhook`). Permission failures file a stall issue (FR #5164). When Copilot allowance remains, Jeeves POSTs `agents/repos/{owner}/{repo}/tasks` with a `prompt` field (FR #9738: optional `model` from `BOB_COPILOT_MODEL` / allowance `model`, omit = Auto; `base_ref` default `main` via `BOB_COPILOT_BASE_REF`) and announces hand-off/completion as seat nick `copilot`. Concurrent in-flight Copilot seats = `copilot-jobs.json` length; `tick()` dispatches one job per pass. FR #5172 / #7255 / #7288 / #7371 / #7377 / #7382: allowance is `GET /copilot_internal/user` (dedicated fixed-rate 60s fleet fetch on Jeeves; watchdog poke independent of outbox drain; genuine `unlimited` or remaining/percent > 0). FR #9781: when GitHub sets `unlimited=true`, digest publishes `state=ok` `unlimited=true` even if `remaining=0` / `overage_permitted=false` (CCA create can still succeed). Finite `unlimited=false` with `remaining=0` stays exhausted. OpenCode free/Go and Cursor (FR #7289, CredMan `Bobiverse/CursorAccess`) are the same fleet minute tick (`fleet_pools` on the digest). Credentials for Copilot/OpenCode: CredMan then Jeeves-root files (see `jeeves/docs/fleet-pools-credentials.md`); digest `source` is a tag only. FR #5316 / #5515: an out-of-tokens / quota-exhausted Copilot response persists a cooldown in `copilot-allowance.json` (`exhausted_until`) until `quota_reset_date` 00:00 UTC from `GET /copilot_internal/user`, or 00:00 UTC on the 1st of the next calendar month if that field is missing (`exhausted_until_source` = `api` or `fallback-1st`). Other fuels keep the 7-day pause unless a reset date is available. Jeeves announces once (`copilot out of tokens - paused until <UTC> (<source>)`), releases rows held by nick=copilot, and does not dispatch or probe until the cooldown ends. Digest `resume_at` / `resume_source` show when Copilot comes back. FR #5397: `cooldown_active(..., fuel=)` reads `fuels.<name>.exhausted_until`; Copilot still writes the legacy top-level key; exhausting cursor/grok does not pause Copilot or release Copilot rows. FR #5433: mark_tokens_exhausted keeps an already-active until and skips a second pause announce; an expired until still extends and announces. Digest `copilot` pool shows `state=exhausted` and `resume_at`. Chair calls `ensure_repo_webhook` on startup and hourly. Digest `copilot` pool is shown once on TipForm. FR #6148 / FR-008 / FR #6204 / #12173: `observe_quota` refreshes Copilot into `copilot-observation.json` on the bob ear digest path (`bobreport.fetch_live_copilot_pool`), not on the Jeeves chair `_copilot_tick` (dispatch-only there); 300s cache when dispatch is enabled or observation is explicitly opted in (`BOB_COPILOT_OBSERVE` / allowance `observe`); default with dispatch off is no quota GET on the ear path unless opted in; `fetched_at` advances only on successful parse; `pool_for_digest` prefers the newer successful observation over allowance and keeps cooldown `resume_at` from allowance. TipForm/Status mark aged `fetched_at` stale (900s) even when `resume_at` is still in the future. FR #5847: a draft Copilot FR implement PR (`copilot/fr-<N>-*` head, or `app/copilot-swe-agent` + Closes/Fixes #N) enters the MRB queue; stuck-sweep marks the held FR done (`COPILOT_PR`) and never releases `accepted_holder_gone` or starts a second Copilot task for that issue.

### Digest lock watchdog (FR #1136 / FR #1388)

BobCallback / `bobreport.digest_lock` self-heals a wedged `digest.lock` (empty, older than `BOB_DIGEST_LOCK_STALE_S` default 30s, dead holder PID, or a **foreign** live holder older than `BOB_DIGEST_LOCK_FOREIGN_S` default 12s — e.g. chair `irc_agent` leaving the lock while `:7700` needs it): logs `lock-broken age=… pid=… reason=…`, bounded acquire + one break-and-retry, then HTTP **503** instead of hanging. A daemon thread probes loopback `GET /health` every `BOB_CALLBACK_HEALTH_S` (default 30s) and breaks a stale/foreign lock on failure. Fresh locks held by **this** BobCallback PID are kept. `GET /health` reports `lock_pid` / `pid`. Startup binds `:7700` **before** `drain_pending` so a blocked drain cannot leave the process alive with no LISTEN. **FR #7618 / #9236:** `serve_forever_guarded` reports and exits non-zero on accept/serve fatals (including `MemoryError`) so NSSM restarts instead of leaving the port bound but dead; the same health loop self-probes with budget `BOB_CALLBACK_LISTENER_PROBE_S` (default 10s) and exits after `BOB_CALLBACK_LISTENER_PROBE_FAILS` consecutive failures (default 2). Before any self-exit the process logs `free_mb=` and the last exception type. When free physical memory is below `BOB_CALLBACK_LOW_MEM_MB` (default 512), the self-probe backs off up to `BOB_CALLBACK_LOW_MEM_MAX_DEFER` times (`BOB_CALLBACK_LOW_MEM_BACKOFF_S`, default 15s) instead of crash-looping; a final low-memory exit raises a deduplicated intake issue (`http-listener-fault|self-probe-low-memory|…`). Prior-clean at reconnect retries each scan (`BOB_PRIOR_SCAN_ATTEMPTS` default 3, `BOB_PRIOR_SCAN_BACKOFF_S` default 2s) so the first restart after a self-exit can survive a transient CIM failure. FR #2595: `drain_intake_outbox` (used by startup `drain_pending` and `Drain-BobiverseIntakeOutbox.ps1` / `python intake.py drain`) is receipt-aware — drops `do-not-file` probes, records DONE/twin/GIVEUP harvest receipts without opening draft PRs, dedupes by idempotency key and existing `intake/<iid>` PRs, supports `--dry-run` counts, and only files remaining real playbooks/issues. FR #5359: `ChairJobs` also retries `intake/outbox` on a timer with backoff and immediately after a successful GitHub resync; `drain_intake_outbox_all` walks the whole queue in batches of 20 (not only the first 20). Digest GET exposes `intake_outbox.count` / `oldest_age_s` / `gh_cli`. Missing `gh` is a loud `--self-test` error (`check_gh_cli`) and is announced on `#bobiverse`.

### Task principal must match digest home (FR #1316)

Scheduled task **BobCallback** must run as the same Windows account that owns `--home` (typically Administrator / Interactive for `C:\Users\Administrator\.bobiverse`). Registering it as **SYSTEM** (`S-1-5-18`) against an Admin profile home causes cross-principal `digest.lock` / ACL fights: the process can sit **Running** with no LISTEN on `:7700`, or LISTEN while HTTP hangs. `Install-Jeeves.ps1` calls `Register-BobCallbackTask.ps1` (Interactive home owner, never `/RU SYSTEM`). Startup refuses a non-writable home (exit 2) and bind failure (exit 1) so Task Scheduler can restart. `Start-Jeeves.ps1` treats task Running + no LISTEN after ~15–20s as a wedge and falls back to user-context `Start-Process`.

```powershell
.\scripts\Register-BobCallbackTask.ps1 -Start
Get-ScheduledTask BobCallback | Select-Object TaskName, State, @{n='RunAs';e={$_.Principal.UserId}}
Invoke-WebRequest http://127.0.0.1:7700/health -UseBasicParsing
```

## Placeholder curls

Replace the host as needed. Bodies are minimal scaffolds.

### GET digest

```bash
curl -sS "https://bob.ntsa.uk/bob/v1/report"
```

### GET builds catalog (FR #8490)

Serves the validated JSON array from digest-home `builds-catalog.json` (missing file → `[]`). Each entry needs `name`, `yml` (`owner/repo` or `owner/repo:path`; path may not contain `..`, absolute/drive forms, or `?#%`/whitespace), `output` (artifact export dir; no whitespace), `install` (`fleet` or a machine id); optional `dep` (list, documentation only), `version` (numeric `x.y.z` / `x.y.z.w`), `ref`. Invalid rows are skipped. Chair `!build` loads the digest-home file first and only falls back to this HTTP endpoint when local catalogs are empty (FR #8770). Ops `!build n` builds the selected `yml` path, copies pack artifacts into `output`, then reinstalls on `install` (fleet expands from `registered-machines.json`). Example seed: `common/defaults/builds-catalog.example.json`. **Writes** (`PUT` / `POST` / `PATCH` / `DELETE`) use the peer allow-list documented below (FR #14212).

```bash
curl -sS "https://bob.ntsa.uk/bob/v1/builds"
```

### GET models / Weights rows (BOB-01 / FR #8707 / FR #8819 / FR #9258)

Serves `{"clis":{…},"mcps":[{id,label},…],"agents":[…]}` for the Weights grid (FR #14274: published MCP catalog plus per-agent `mcps` on/off map). `agents` is one row per agent (Agent / CLI / Model / Context / Effort). Missing or empty digest-home `models-catalog.json` returns built-in rows for Plan, Priority, Jeeves, Grok, Cursor, Opencode, Opencode-Free, Copilot with empty `model` / `context` / `effort` placeholders (FR #9746: Copilot empty model = omit / GitHub auto).

**FR #9258 (Grok-only context/effort):** context and effort apply only to the Grok CLI. Allowed contexts are `256` or `500`; allowed efforts are `high`, `medium`, or `low` (case-insensitive). Cursor and OpenCode catalog rows are valid with empty `contexts` / `efforts`, so the Weights form and tray start dialog offer those dropdowns only for Grok. Non-Grok stored `workerStartContext` / `workerStartEffort` values are ignored and dropped on the next write; pass status is `not-applicable`.

`clis` is the nested allow-list for dropdowns (FR #11391: public keys are **Grok Build** and **Copilot** only; Grok and Cursor combo rows from `models-valid-combos.json` merge into `Grok Build.models`):

```json
{"clis":{"Grok Build":{"models":{"<model>":{"contexts":{"256":{"efforts":["high","medium","low"]},"500":{"efforts":["high","medium","low"]}}}}},"Copilot":{"models":{}}},
 "agents":[{"agent":"Plan","cli":"Grok","model":"","context":"","effort":""}]}
```

Built from digest-home `models-valid-combos.json` (BOB-03/04; internal lowercase keys still include `grok`, `cursor`, `opencode`, `copilot`). **OpenCode is not a public `clis` key** on GET (FR #11391). `POST /bob/v1/models/refresh` stores discovered Grok+Cursor ids under lowercase `grok-build` and drops legacy per-CLI `grok`/`cursor`/`opencode` catalog nodes on refresh. A CLI with no catalog entry returns `models: {}` (still 200 — no invented names). Weights dropdowns bind to `Grok Build.models` for Grok-fleet ids; `agents[]` may still list legacy `cli` labels until the held agent-row slice lands. Example agents seed: `common/defaults/models-catalog.example.json`.

```bash
curl -sS "https://bob.ntsa.uk/bob/v1/models"
```

### PUT models / Weights rows (BOB-02 / FR #8708 / FR #8819)

Full-replace fleet Weights in digest-home `models-catalog.json`. Public IIS `BobModelsWebhook` forwards **GET|HEAD|POST|PUT** (FR #9273 grouped `^(GET|HEAD|POST|PUT)$`); PATCH stays blocked at IIS (backend would 405). Peer allow-list still applies on the chair (`BOB_REPORT_ALLOW`). Returns 204 when changed, 200 when unchanged. Agent row **`cli` is read-only** (FR #8819): a body that changes `cli` for a known agent returns **400** and leaves the store unchanged. Primary validation of model/context/effort is the Weights form dropdowns from `clis[row.cli]` (no POST validate required for this FR).

```bash
curl -sS -X PUT "http://127.0.0.1:7700/bob/v1/models" -H "Content-Type: application/json" --data-binary @weights.json
```

### POST models refresh (FR #8820)

`POST /bob/v1/models/refresh` rebuilds the per-CLI `clis` catalog inside digest-home `models-catalog.json`. Two body shapes:

1. **Chair listing** (empty body or `{"clis":["grok","cursor","opencode"]}`): runs each CLI's official listing command on the chair (no scraping, no cloud API keys). Prefer this only on hosts that have the CLIs installed.
2. **Client catalog (FR #9266 / BOB-TRAY-UI-06):** Weights **Refresh models** discovers models on the seat, then POSTs:

```json
{"source":"weights-client","clis":{"grok":["id",...],"cursor":[...],"opencode":["provider/model",...]}}
```

`clis` values may also be `[{"model":"id"}, ...]`. The chair merges the supplied ids and never spawns Grok/Cursor/OpenCode for this path (walrus has no seat CLIs / tokens). Response includes `"source":"weights-client"` when that path ran.

| CLI | Command | Resolver order (chair listing only) |
|-----|---------|--------------------------------------|
| Grok | `grok models` | `BOB_GROK_EXE`, `%USERPROFILE%\.grok\bin\grok.exe` (preferred), PATH `grok` (skip `WindowsApps`) |
| Cursor | `agent models` | `BOB_CURSOR_AGENT`, `%LOCALAPPDATA%\cursor-agent\agent.cmd`, PATH `agent.cmd` / `cursor-agent.cmd` (never `agent.exe`; `.cmd` via `cmd.exe /c`) |
| OpenCode | `opencode models` | `BOB_OPENCODE_EXE`, `%LOCALAPPDATA%\Programs\opencode\opencode.exe`, WinGet Links, PATH (skip `WindowsApps`) |

FR #9589: discover drains stderr (no pipe deadlock), does not redirect stdin, default timeout 45s (`BOB_MODELS_DISCOVER_TIMEOUT_MS`), and Weights status shows per-CLI reasons (`timeout` / `auth_required` / `not_installed`).

Vendor docs: [xAI CLI](https://docs.x.ai/docs/cli), Cursor agent changelog, [OpenCode CLI](https://opencode.ai). Captured fixture samples live under `common/tests/fixtures/models_refresh/` (dated headers).

Rules:
- A failed or empty listing leaves that CLI's existing catalog untouched and reports `status: failed` with a fixed reason (`not_installed`, `timeout`, `exit_nonzero`, `spawn_error`, `empty_listing`).
- New models are stored with empty `contexts` / `efforts` (operator/seed enrich later). Existing listed rows keep their metadata.
- Agent selections are never rewritten. GET `/bob/v1/models` adds response-only `stale: true` when a row's model is non-empty and absent from `clis[lower(cli)].models`.
- Rate limit: one attempt per CLI per 60 s (in-memory; process restart resets). A second call inside the window returns **429** `rate_limited` with `retry_after_s` and changes nothing.
- BOB-04 seeds (`models-valid-combos.json`) remain the starting allow-list until the first successful refresh writes `refreshed_at` on a CLI entry in `models-catalog.json`.
- Peer gate: same `BOB_REPORT_ALLOW` allow-list as other POSTs. IIS `BobModelsWebhook` (`^bob/v1/models(.*)`) forwards GET|HEAD|POST|PUT (FR #9224 / FR #9273); PATCH stays blocked at IIS.
- Operator check (chair listing): the `ircJeeves` service account must be able to run each CLI non-interactively; otherwise that CLI reports `failed`. Fleet seats use the Weights client catalog path instead.

```bash
curl -sS -X POST "https://bob.ntsa.uk/bob/v1/models/refresh"
curl -sS -X POST "https://bob.ntsa.uk/bob/v1/models/refresh" \
  -H "Content-Type: application/json" \
  -d '{"source":"weights-client","clis":{"grok":["grok-4"]}}'
```

### Models validation (form-only — Si 2026-11-22 / FR #9258)

There is **no** `POST /bob/v1/models/validate`. Available model / context / effort per CLI belong on **GET `/bob/v1/models`**. The Weights systray form shows current values and offers those options as dropdowns — that is the validation. Context and effort dropdowns are populated only for Grok (`256`|`500`, `high`|`medium`|`low`); Cursor/OpenCode rows have empty lists. A POST to `/bob/v1/models/validate` returns **404** `no_models_validate`.

### POST report (status / ops)

```bash
curl -sS -X POST "https://bob.ntsa.uk/bob/v1/report" \
  -H "Content-Type: application/json" \
  -d "{\"op\":\"ping\",\"machine\":\"example-host\"}"
```

### POST git webhook (GitHub-shaped)

```bash
curl -sS -X POST "https://bob.ntsa.uk/bob/v1/git" \
  -H "Content-Type: application/json" \
  -H "X-GitHub-Event: issues" \
  -d "{\"action\":\"opened\",\"repository\":{\"full_name\":\"SimonBarnett/bobiverse\"},\"issue\":{\"number\":1,\"title\":\"example\"}}"
```

Fleet hooks subscribe to the chair's eight events: `issues`, `issue_comment`, `pull_request`, `pull_request_review`, `push`, `check_suite`, `check_run`, `workflow_run` (FR #5170 / #7467). Handled by the receiver (enqueue + apply): all of those except `workflow_run`, which is acknowledged with **204** and ignored (CI / merge-on-green state comes from `check_run` + resync; announcing every workflow would flood IRC). Other unhandled events also return 204 after the owner gate and do not consume the per-repo rate budget. A `lesson(<book>):` harvest tip enqueues MRB on `opened` from the title (no wait for `harvest-lesson`). If that webhook is missed, `pull_request` `labeled` backfills the same row (FR #4955). `pull_request`/`issues` deliveries also invalidate that repo's open issues/pulls list ETags so the next reconcile re-GETs even when enqueue missed (FR #4959). Product titles do not invent an MRB from a stray label. Repo setup: `tools/bob_git_hook.py` (eight events; `--secret-file` signs replay and sets the hook secret) / `tools/New-BobGitWebhook.ps1` (unsigned creator — the chair reconciler adds a provisioned secret on its next cycle). GitHub masks hook secrets, so the reconciler can detect a *missing* secret but not a mismatched one.

**Git secret rollout:** (1) write `github-webhook.secret` under `BOB_CONFIG_DIR` (or point `BOB_GIT_WEBHOOK_SECRET_FILE`), (2) run the chair webhook ensure or `bob_git_hook.py --secret-file`, (3) confirm signed deliveries are 2xx, (4) remove `BOB_GIT_ALLOW_UNSIGNED`. Rotation requires a BobCallback / Jeeves restart so the receiver reloads the file. **Recovery:** GitHub does not auto-retry; use manual/API redelivery within ~3 days for 503s; pending envelopes drain on restart; `!resync` / hourly reconcile rebuilds current state; IIS may return 502.3 while the listener is unbound during restart.

### POST intake (harvest) — no secret

```bash
curl -sS -X POST "https://bob.ntsa.uk/bob/v1/intake" \
  -H "Content-Type: application/json" \
  -d "{\"kind\":\"harvest\",\"title\":\"example lesson\",\"body\":\"…\",\"repo\":\"SimonBarnett/bobiverse\"}"
```

Optional **`dedupe_key`** (FR #4963, at most 128 chars; else `400 bad_dedupe_key`): scoped per `repo`. When omitted on `kind=issue|fr`, intake derives a stable `msgfp:` key from a normalized title+body fingerprint (FR #6196: strips timestamps, intake ids, machine-pid nicks, `lag_s`, `elapsed_ms`, job ids; exact match only; no fuzzy merge). An explicit `dedupe_key` is tried first. Decision order after allowlist/redaction (intake POST is not HTTP rate limited):

1. **`idempotency_key`** — same POST retry is a no-op (`duplicate: true`, original `action`/`number`/`url`).
2. **`dedupe_key`** — open match: comment (`action=commented`); closed match: reopen then comment (`action=reopened`) unless the keeper is locked or an ops-closed intake receipt (`seat GIVEUP` / `seat NACK` / `reap: silent` / `no local git checkout` class, FR #14455) — then comment only (`action=commented`) and leave state closed.
3. **title + signature** (FR #8019) — when the caller key misses (or was omitted), the same normalized title+body against an open issue comments instead of filing a twin. Covers per-job keys such as OpenCode hard-ceiling kills. A genuinely different title or error text still files a new issue. New filings index both the caller key and the `msgfp:` fingerprint (rebuilt from `gh issue list --search` / signature scan if the index is lost).
4. **receipt roll** (FR #12491) — `reap: silent`, `seat GIVEUP`/`seat NACK` wire receipts, and bare `cloud seat GIVEUP` / `giveup_no_reason` titles comment onto the oldest open issue of that class and return `action=duplicate_closed` with the closed duplicate `number` and open `keeper`. Product `FIX:` / `FR #…` titles that merely mention GIVEUP stay ordinary filings. The ticket-closure reap/ear-nack auto-close passes skip these receipt classes so open keepers are not swept.

Response fields stay backward compatible: `intake_id`, `url`, `queued`, `duplicate`, `state`, plus `action` (`filed`|`commented`|`reopened`|`duplicate_closed`), optional `keeper`, and `number`. Outbox rows carry `dedupe_key`; `drain_intake_outbox` (FR #2595) runs the same comment/reopen/file decision (no duplicate comments on a re-drain).

```bash
curl -sS -X POST "https://bob.ntsa.uk/bob/v1/intake" \
  -H "Content-Type: application/json" \
  -d "{\"kind\":\"issue\",\"repo\":\"SimonBarnett/a-search\",\"title\":\"import failure: awin merge\",\"body\":\"merge threw\",\"idempotency_key\":\"run-2026-10-25-1\",\"dedupe_key\":\"awin|feed-1|E_MERGE\"}"
```

Use a **single** `/bob/v1/intake` for harvest; do not add `/bob/v1/harvest`.

Intake `repo` must match `owner/name` and be under **`SimonBarnett/*`** (FR #3135) or the POST returns **403** `repo_not_allowed`. Non-SimonBarnett owners stay denied unless explicitly listed in `DEFAULT_ALLOW_REPOS` later. Known products (`bobiverse`, `skills-visionary`, `priority-mcp` — GitHub alias of the former `agentic_fomprep` name — `a-search`, `trutex`, `jeeves-mcp`) remain documented examples (FR #94; FR #3023; FR #3050; FR #7121; FR #9690). Private repos are eligible (visibility is not a gate). Queue behaviour uses `!ignore` / `!focus` — not a second hardcoded intake list.

After intake allow-rule changes merge to `main`, **Sync/compose (or restart) ircJeeves on walrus** (Ergo/chair host; ionos deprecated) so the live webhook picks it up — source-on-main alone does not update a stale install (FR #3117 / #3122 class). Monitor: `Test-JeevesMonitorIntakeAllowlist.ps1`.

### POST jira — no secret

```bash
curl -sS -X POST "https://bob.ntsa.uk/bob/v1/jira" \
  -H "Content-Type: application/json" \
  -d "{\"summary\":\"example\",\"description\":\"…\",\"project\":\"BOB\"}"
```

### Hours webhook (FR #3450) — no secret

Agents POST partial work-time entries as source material for Priority timesheets. Nothing here writes to Priority. Day filters use **Europe/London**. Open entries with no heartbeat past `BOB_HOURS_OPEN_TIMEOUT_MIN` (default 120) become `auto_closed` with `end` at auto-close time and `duration_minutes` from `start` through that time (FR #14645; not the create-time `last_heartbeat` when the agent never heartbeats). Store lives under digest home `hours/`. Canonical field names live here (FR #3673); agent skill books must match this schema.

**Idempotent create:** Repeating `POST /bob/v1/hours` with the same `idempotency_key` returns HTTP **200** and the stored entry (no second row). For an **`open`** entry only, the replay body may update `customer`, `project`, `description`, `repo_url`, `tickets`, `billable_hint`, `priority_project`, `wbs`, or `evidence` when those values differ from the first create (FR SimonBarnett/priority-mcp#1229). `start`, `end`, `agent`, `on_behalf_of`, and `username` from the first create are not changed on replay. **`closed`**, **`auto_closed`**, and **`withdrawn`** entries are not modified on replay; use `supersedes` or `POST .../withdraw` then a new key per `hours-correct`. There is no `PATCH /bob/v1/hours/{id}`.

**Agent field map (accepted vs rejected):**

| Accepted body / query field | Rejected aliases (do not send) |
|---|---|
| `start` (ISO-8601 datetime) | `started_at`, `start_at`, `started`, `from` |
| `end` (ISO-8601; omit for open) | `ended_at`, `finish` |
| `customer` | `customer_slug` |
| `project` | `project_slug` |
| `on_behalf_of` | — |
| `idempotency_key`, `agent`, `repo_url`, `description`, `source`, optional `tickets`, `billable_hint` | credential keys (`password`, `token`, …) — rejected |

**Create errors (FR #3673):** missing/empty `start` → `{"error":"missing_start","hint":"expected: start"}` (adds `rejected_aliases` when an alias was sent). Unparseable `start` → `{"error":"bad_start","hint":"start must be ISO-8601 datetime"}`. GET list/summary/export without `user` → `{"error":"user_required","hint":"?user=USERLOGIN"}`.

```bash
# Create (open entry)
curl -sS -X POST "https://bob.ntsa.uk/bob/v1/hours" \
  -H "Content-Type: application/json" \
  -d "{\"idempotency_key\":\"seat-1\",\"agent\":\"Haitch\",\"on_behalf_of\":\"SimonB\",\"start\":\"2026-10-08T09:15:00+01:00\",\"customer\":\"ce-priority\",\"project\":\"dayworks\",\"repo_url\":\"https://github.com/SimonBarnett/ce-priority\",\"description\":\"Draft Day Works hours\",\"source\":\"marchhare\"}"

# Create closed in one POST (start + end) — returns status:closed and duration_minutes
curl -sS -X POST "https://bob.ntsa.uk/bob/v1/hours" \
  -H "Content-Type: application/json" \
  -d "{\"idempotency_key\":\"seat-1-closed\",\"agent\":\"Haitch\",\"on_behalf_of\":\"SimonB\",\"start\":\"2026-10-08T09:00:00+01:00\",\"end\":\"2026-10-08T17:00:00+01:00\",\"customer\":\"trutex\",\"project\":\"deposco\",\"description\":\"Closed day\",\"source\":\"cloud\"}"

# Heartbeat / close / withdraw
curl -sS -X POST "https://bob.ntsa.uk/bob/v1/hours/<id>/heartbeat" -H "Content-Type: application/json" -d "{}"
curl -sS -X POST "https://bob.ntsa.uk/bob/v1/hours/<id>/close" -H "Content-Type: application/json" \
  -d "{\"end\":\"2026-10-08T11:00:00+01:00\"}"
curl -sS -X POST "https://bob.ntsa.uk/bob/v1/hours/<id>/withdraw" -H "Content-Type: application/json" -d "{}"

# List / summary / export (user= is required)
curl -sS "https://bob.ntsa.uk/bob/v1/hours?user=SimonB&from=2026-10-08&to=2026-10-08"
curl -sS "https://bob.ntsa.uk/bob/v1/hours/summary?user=SimonB&date=2026-10-08"
curl -sS "https://bob.ntsa.uk/bob/v1/hours/export?user=SimonB&from=2026-10-08&to=2026-10-08&format=csv"
```

### Builds catalog (FR #8490 / write FR #14212)

`GET /bob/v1/builds` returns a JSON array of catalog rows (`name`, `yml`, `output`, `install`, `dep`, `version`, `ref`). Schema and validation live in `common/scripts/builds_catalog.py`. Writes persist to `builds-catalog.json` under digest home (and to gitjobs SQL when configured).

| Verb | Body | Effect |
|------|------|--------|
| PUT | JSON array of row objects | Replace whole catalog |
| POST | One row object | Insert or replace row with same `name` |
| PATCH | Object with required `name` plus fields to change | Merge onto existing row |
| DELETE | `?name=<display name>` and/or `{"name":"<display name>"}` | Remove row |

Allow-listed peers only (`BOB_REPORT_ALLOW`). Foreign peer → `403` `allowlist required`. Bad schema → `400` with `error`. Missing row on PATCH/DELETE → `404`. Body cap 256 KiB → `413`.

```bash
# Read (public)
curl -sS "https://bob.ntsa.uk/bob/v1/builds"

# Replace catalog (loopback / allow-listed peer only)
curl -sS -X PUT "http://127.0.0.1:7700/bob/v1/builds" \
  -H "Content-Type: application/json" \
  -d '[{"name":"Example MSI","yml":"SimonBarnett/bobiverse","output":"D:\\\\Temp\\\\out","install":"fleet","dep":["bob-ear"],"version":"","ref":"main"}]'

# Upsert one row
curl -sS -X POST "http://127.0.0.1:7700/bob/v1/builds" \
  -H "Content-Type: application/json" \
  -d '{"name":"Example MSI","yml":"SimonBarnett/bobiverse","output":"D:\\\\Temp\\\\out","install":"fleet","dep":[],"version":"1.2.3","ref":"main"}'

# Patch version on an existing row
curl -sS -X PATCH "http://127.0.0.1:7700/bob/v1/builds" \
  -H "Content-Type: application/json" \
  -d '{"name":"Example MSI","version":"1.2.4"}'

# Delete by name
curl -sS -X DELETE "http://127.0.0.1:7700/bob/v1/builds?name=Example%20MSI"
```

## Local assert

```powershell
# TipForm digest path smoke (bob install):
.\scripts\Assert-BobDigestWebhookLocal.ps1 -InstallRoot <ai root>\bob
```

## Offline / resume

When the handler is offline, webhook intakes should be cached and processed on resume (chair/cache policy — expand when listener lands).

### Intake (gitjobs)

`POST /bob/v1/intake` is not rate limited. Accepted issue, FR, harvest, and skill rows are stored in `gitjobs.Intake` on `WALRUS\BOB` database `git`, with `RepoId` pointing at `gitjobs.Repo`. Titles that match after the reporting machine name and digits are removed share the original GitHub issue: the new report is a comment, and that original number is stored on the intake row. BobWebhooks posts pending intake rows every 2 minutes (no intake rate limit) and writes the GitHub issue number into the digest `intake/records` file and into `gitjobs.Intake.IssueNumber`. That same number is enqueued on the digest as `repo FR #N`.

## Intake errors (FR #611)

`POST /bob/v1/intake` returns JSON `{"error":"<code>"}` on 400/403. `Report-BobiverseIntakeIssue.ps1` surfaces that `error` in `intake_error` / `error` (not only `(400) Bad Request`). Permanent validation codes (`bad_title`, `bad_kind`, `payload_too_large`, …) are dropped on `Invoke-BobiverseHarvest -Flush` instead of retrying forever. Titles must be 1–200 characters.

## Intake ARR 502.3 (FR #1014)

When public /bob/v1/intake returns IIS **502.3**, BobCallback is not listening on 127.0.0.1:7700. See [fr-1014-intake-arr-restore.md](./fr-1014-intake-arr-restore.md). Assert: .\scripts\Assert-BobIntakeLocal.ps1.

**FR #9246 / #9273 post-install probe:** `Install-BobWebhooks.ps1` GETs `$Backend/bob/v1/report` after writing rules, then sends a no-op `PUT /bob/v1/models` expecting a backend status (400/403/2xx), never an IIS HTML 404. Default is WARN when the backend is down or PUT is not forwarded; pass `-RequireBackend` to fail the install, or `-SkipBackendProbe` in unit tests. IIS `BobModelsWebhook` forwards GET|HEAD|POST|PUT.


## Jeeves appliance static assets (FR #7411)

`Install-BobWebhooks.ps1` copies `jeeves-butler.ico` and `ntsa-gut-logo.png` to `<IIS physical>/jeeves/assets/`. The `BobJeevesAppliance` rewrite skips `/jeeves/assets/` so IIS serves those files (`.ico` / `.png` allowed). Login HTML uses prefix-aware `/jeeves/assets/...` when mounted at `/jeeves`. Packed installs also resolve the butler from `assets/jeeves-butler.ico`.

## Front-page HTML docs (FR #6453 / FR #8835)

**FR #9774 sparse CI:** `.github/workflows/build-jeeves-webhooks.yml` checks out site-kit roots only (`jeeves/www`, `jeeves/assets`, the webhooks scripts, tray logos, `common/scripts`) plus the workflow file itself, and uploads artifact `jeeves-webhooks` (includes `MANIFEST.json`). It does not sparse-checkout `jeeves/**`.

**FR #9776 !build:** `.bobiverse/build-webhooks.yml` (catalog seed `common/defaults/builds-catalog.example.json`, install `flamingo`) packs the site kit via `Pack-BobWebhooksSiteKit.ps1`. The artifact is `MANIFEST.json`. The recipe does not list `jeeves-*.msi` or `ergo.exe`.

**FR #9778 pack:** `Pack-BobiverseRelease.ps1 -Product jeeves` (release, without `-SkipMsi`) copies `www` from `-WebhooksArtifactDir` or `BOB_WEBHOOKS_ARTIFACT_DIR` and requires `MANIFEST.json` there. It fails when that input is missing. `build-jeeves-msi.yml` builds the site kit and passes `-WebhooksArtifactDir`. `-SkipMsi` tests may still stage `jeeves\www`.

Static pages under `jeeves/www/irc-ntsa/`. Browse `https://bob.ntsa.uk/` (keeps the `bobiverse acme` marker), `https://bob.ntsa.uk/docs/webhooks/`, and `https://bob.ntsa.uk/downloads`.

**Coverage rule (FR #8835):** every public route under `/bob/v1/*` served by Jeeves/BobCallback (plus local health/digest and outbound stall/wake) MUST have (1) a card in Webhooks & API on the home page, (2) a page under `docs/webhooks/`, and (3) a row on `docs/webhooks/index.html`. Registry: `common/scripts/bob_webhook_docs.py`. Route inventory: `common/scripts/bob_route_inventory.py`. Enforced by `common/tests/test_fr8835_webhook_docs_route_coverage.py` (also run from `pytest-ascii-bom`). Coming operations (models PATCH) use DocEntry.status="coming" until served. POST models/refresh (#8820) and PUT models (#8708 / #8819 / #9122 / #9273 IIS forward) are live.

**Static-only content publish (FR #8835 / #8803):** for HTML/docs-only updates, copy `jeeves/www/irc-ntsa/**` to the IIS site physical path **excluding `web.config`**, `*.bak`, and `_backup-*`, and do **not** delete live files. Do **not** re-run `Install-BobWebhooks.ps1` for content-only changes --- that installer rewrites WebSocket rules (#8803). Use `Install-BobWebhooks.ps1` only when rewrite rules or site wiring must change. Regenerate pages with `python common/scripts/gen_bob_webhook_docs_html.py` after registry edits.

**Publish backups (FR #8887):** `Install-BobWebhooks.ps1` writes rollback copies under `-BackupRoot\_backup-www-<site leaf>` (default: parent of `-PhysicalPath`; `Install-Jeeves` passes the install root, e.g. `C:\ai\jeeves\_backup-www-irc-ntsa`). Never place `_backup-*` or `*.bak` inside the IIS web root. The shipped `web.config` denies `.bak` (fileExtensions) and the URL sequences `_backup-` / `.bak/` so a stray backup is not served. Removing legacy live-root backups on walrus is a one-off for Slab (Si go) and is outside the installer PR.

**Walrus verify checklist (FR #8887):** after publish, confirm `https://bob.ntsa.uk/web.config.fr8803.anything.bak` and `https://bob.ntsa.uk/downloads/_backup-20261115-x/` return 404/403 (not 200). Upper-case `_BACKUP-` must also stop. Working routes (`/`, `/bob/v1/models`, `/downloads/`) still 200. Owner sign-off before declaring green.

FR #7413 publishes unauthenticated <code>/jeeves/commands</code>. FR #7410 / #7528 downloads shelf. FR #7414 (publish path): when rewrite/site wiring must change, re-run `Install-BobWebhooks.ps1` after git pull / compose so walrus IIS stays in sync — it can publish `site.css`, `downloads/`, `jeeves/commands/` (when present), and `docs/` (opt-in `-PublishWww` / `-SiteKit` per #8803). FR #7442: site-root `/favicon.ico` is the Bob tray icon; `web.config` maps `.ico` to `image/x-icon` and does not rewrite `/favicon.ico` to Jeeves. Optional `-WwwSource` overrides the tree for installer tests.
