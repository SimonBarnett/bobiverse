# Airc remote control (protocol sketch)

See **[feature-request-airc-remote-control-2026-10-01.md](./feature-request-airc-remote-control-2026-10-01.md)** for LOCKED success metrics.

## Today (v0.1.x)

Authenticated PRIVMSG to `{machine}_console` runs PowerShell (or `cmd:` / `psb64:`) and returns Query lines `out`/`err`/`DONE id=??? exit=???`. The bob ear appends those to `<bob home>\airc-replies.jsonl` (FR #1546). `Invoke-AircRemote.ps1 -Outbox ??? -ReplyFile ???` prefixes `id=<corr>` and waits for matching DONE (non-zero exit on timeout). **FR #5826:** `ConvertFrom-AircRemoteReply` exposes a structured `CredHello` (`Token`/`Pub`/`Exp`/`Alg`/`Target`) for a validated `CRED-HELLO` + `DONE ... exit=0 cred-hello` frame; `Body`/`StdOut` still redact `token=***`. After the ear drains a `CRED-SEAL` outbox record it blanks that record in place (same byte length) before checkpointing `.pos` --- best-effort retention (crash between scrub and checkpoint, downtime before drain, incomplete tails, concurrent writers, and optional raw `irc.log` or `-ReplyFile` may still hold ciphertext briefly). A lost final acknowledgement needs a new HELLO, not token replay.


**FR #4796 (driver pacing):** multi-line outbox bursts (`-Action Put` chunks) sleep `-OutboxPaceMs` (default 800, matches bob ear `FLOOD_S`) between lines. After a large reply (`>= -BurstReplyThreshold` out/err lines), `Invoke-AircRemote` sleeps `-PostBurstCoolMs` (default 2000) before returning so sequential Commands do not stack under Ergo fakelag. The bob ear also uses `CONSOLE_OUTBOX_FLOOD_S` (default 1.5s, env `BOB_CONSOLE_OUTBOX_FLOOD_S`) when draining `PRIVMSG *_console` from `home\outbox.txt`. Console reply token-bucket / truncate is FR #4790.

**FR #5838 (IRC PUT):** `PUTEND id=<job> seqs=<N>` requires an explicit non-negative chunk count (`0` for an empty file). Missing/empty `seqs=` returns exactly one `err id=<job> code=put-seqs-required`; no file is replaced and the upload remains receiving so the trailer can be corrected. An incomplete chunk set returns `code=order` with comma-separated `missing=` sequence numbers to resend (`-` means none), plus an `unexpected=` count of sequences above N. The resend list is limited to 32 entries; `missing_more=` counts the rest. Resend the missing CHUNKs and retry PUTEND with the same id; repeat if more entries remain. A non-zero `unexpected=` count means sequences above N arrived --- resending missing CHUNKs cannot fix that; start a new PUT (or correct `seqs=` if N was wrong). Only a complete, size/checksum-validated upload replaces the destination. `Invoke-AircRemote` enforces at least **1300ms** between PUT/CHUNK/PUTEND/DCCLISTEN outbox frames, even with a smaller `-OutboxPaceMs`, including IRC fallback after DCC failure. Hand-driven senders must pace frames too; an error is not evidence that an existing destination is current.

**FR #5678 / #5742 (leading id= framing):** optional correlation frame is exactly `id=<8 hex> ` (eight hex digits + whitespace) before a verb or shell line. A leading `id=` token that is not that form (too long, non-hex, empty) is `err ... code=bad_id need-8-hex` then `DONE id=<token> exit=2` --- never PowerShell and never a freshly minted id. The console service must dispatch `action=bad_id` to IRC (FR #5742); the bob ear accepts non-hex `id=` on those err/DONE lines into `airc-replies.jsonl` so waiters complete.

**FR #5539 / #5588 / #5679 (over-long console PRIVMSG):** the bob ear never splits an over-long `PRIVMSG *_console` body (overflow would run as a second shell). It drops the wire send and writes synthetic `err id=<corr> seq=1 code=too_long bytes=N budget=B` plus `DONE id=<corr> exit=1` into `airc-replies.jsonl` / inbound-transcript so `Invoke-AircRemote` completes. Missing or non-hex `id=` still gets `err seq=1 code=too_long` (+ raw token when present) and `DONE exit=1` --- never a silent drop (FR #5679). Prefer a shorter command or DCC PUT for large payloads.

Concurrent Commands on the same Query are **queued** (FR #2632): one shell in flight plus a short pending list; each job still emits its own DONE. A full queue fail-closes with `busy: prior shell still emitting` + `DONE exit=1` (FR #2612: no hang). `Invoke-AircRemote` retries that busy reply within `-MaxRetries` / `-TimeoutSec` when `-JobId` was not pinned (compat with older airc).

On service stop / session interrupt, DONE for every in-flight and pending shell id is flushed **before** the IRC socket closes (FR #2640 / #2649) with **no per-line FLOOD_S delay** so SCM cannot kill the socket between err and DONE; `_stop_flushed` skips a second finally drain after sock=None. Late worker emits enqueue-only so stop never `sendall`s after close.

```text
PRIVMSG marchhare_console :id=aabbccdd Write-Output ping
PRIVMSG marchhare_console :id=aabbccdd cmd: echo %COMSPEC%
```

## Target verbs (FR)

| Verb | Purpose |
|------|---------|
| `STATUS` | Airc Running + VERSION files (bob/airc/jeeves); replies as `out id= seq=` then `DONE` (FR #2575). FR #7119: when a Cmd/PS job is in flight, the same line also carries `shell_busy=1 shell_job=<8hex>` (queue still bypassed). |
| `VERSION` | Current airc install version from `<ai root>\\airc\\VERSION` (missing -> `-`; no ARP fallback) plus `commit=` / `built=` from `BUILD.json`. `HOTPATCH.json` overlays `commit` and adds `hotpatched=` / `hotpatch=1` without replacing `built=` (FR #5281 / #5534 / #5589); successful UPDATE removes this marker because the release build supersedes the hotpatch (FR #5765). Schema: BUILD `{commit, built_utc}`; HOTPATCH `{commit` or `hotpatch_commit`, `hotpatched_utc`} (legacy `built_utc` on HOTPATCH is the hotpatch time). Same `out id= seq=` + `DONE exit=0` framing; allowed when `shell=off` / `jobs=off` like STATUS |
| plain line | PowerShell (default); UTF-8 `$OutputEncoding` wrap so StdOut keeps Greek/CJK (FR #2580); `$ProgressPreference=SilentlyContinue` so StdErr stays free of CLIXML progress noise (FR #2641); terminating / `Write-Error` StdErr is decoded from CLIXML to plain text with user-relative `At line:` (FR #2910 / #2918) |
| `cmd: ???` | COMSPEC escape hatch (`chcp 65001` prefixed, FR #2580); trailing `\` paths like `cmd: dir C:\` work (FR #3773: `/d /s /c` string cmdline, not list2cmdline) |
| `psb64:<b64>` | `powershell -EncodedCommand` (same UTF-8 wrap) |
| `PUT path` | Write file. Default `via=dcc` (FR #5194 / #7129): caller binds, sends `DCCLISTEN` then `PUT … via=dcc` (no CHUNK); console dials out and reads `token\n` + u32be + body + `sha256\n`, verifies, writes via a temp file, then `DONE`. **FR #5611:** DCC receive + file write run off the IRC thread. Fail-closed (`err … code=dcc-unreachable` or `code=timeout` + `DONE exit=1`) when the console cannot dial (NAT/firewall) — never silent IRC CHUNK (secret files must use DCC or SEAL). `via=dcc` size cap is 2 MiB (`DCC_BULK_SIZE_CAP`, FR #5536). `-ForceIrcPut` is the only CHUNK/PUTEND path (256 KiB). Sandbox rejects `..`, UNC/escape, secret names, and Windows reserved devices (`NUL`, `COM1.txt`, …) with `err … code=bad_path msg=reserved device name` before any write (FR #5610). Set `-DccListenHost` / `AIRC_DCC_LISTEN_HOST` to a host the console can reach. |
| `RUN path` | Execute; end with `DONE id=… exit=…` |
| `GET path` | hash/size + head (80 chars). Does not send the file. |
| `GET path fetch=chunk` then `GETCHUNK id seq` | FR #4795 outbound fetch. Open returns bytes/sha256/seqs only. Each GETCHUNK returns one <=300-byte raw chunk. The next GETCHUNK is the ack; the console never pushes the following chunk. |
| `UPDATE airc\|bob\|jeeves [ver]` | Allowlisted GitHub Release MSI via detached `Update-BobiverseService.ps1` (FR #77). Optional leading `id=<job>` (FR #5532). Reply is `UPDATE accepted id=...` then `DONE id= exit=0` on schedule, or `UPDATE current` + `DONE exit=0` when already up to date (FR #5584); failures use `DONE exit=1`. Bare product (no ver) = **latest** release asset; optional `x.y.z` pin (FR #5280) |
| `PRIORITY prepare [form|report|procedure] <ENAME>` | Typed T$EXEC prep (FR #5286 / #5946 / #6003 / **#10027** / **#10029**): default vendored priority-mcp CLI for form|report|procedure. Legacy form -> WINRUN `FORMPREP <ENAME>` only with ``AIRC_PRIORITY_PREPARE_LEGACY=1`` (no web SDK; FR #6017; FR #6019 default refuses `winrun_password_argv` unless the WINRUN argv-password opt-in env is set; FR #6108: no VIA_EFORM/VIA_EXEC SDK opt-in). Untyped stays procedure-only. Success only if runner ok **and** `EXECPREPLOCK.UPD=N` **and** prep artifact (newest of `.prp` / `.p`; FR #6008) advanced. Reply names type, exec id, prep file. Never SQL-fake UPD; never a password on IRC. **FR #8142:** the human Priority menu is **FORM-PREPARE** (= interactive program `FORMPREP`); `ENAME` is the form name (e.g. `TRANSORDER_T`), not the menu/program name; the Session-0-safe direct program is `FORMPREPDRCT2` via `PRIORITY prepare-form`. Use it after `FORMCLTRIGTEXT` dictionary edits instead of AnyDesk Form-Prep |
| `PRIORITY connect|status [instance-id]` | Allowlisted Priority Web connect/status via CredMan; `out id=` JSON + `DONE id= exit=`; never password on IRC (FR #5284 / #5275). FR #7132: always a console verb (never PowerShell); unconfigured -> `code=not-configured` exit=2. Drive with `Invoke-AircRemote -Action Priority`. See [airc-priority-client.md](./airc-priority-client.md) |
| PRIORITY formStart|subform|getRows | FR #5285 / #5948 / #5991 / #6018 read-only walk via sqlcmd (dictionary TNAME for the company table; no `priority-web-sdk` / `formStart` by default). IRC reply is a columns/count summary within 350 bytes (`ok:true` never `reply-too-large`); full rows go to `jobs/<id>/walk.json`. SDK mjs is opt-in (`AIRC_PRIORITY_FORM_VIA_SDK=1`). Fixture JSON only for SelfTest/`fixture=1`. Expected form-not-found/sql_missing/sql_read_failed/no-access/password-refused/sdk-timeout never auto-file intake; genuine sdk-fault still intakes with sdk_message. Allowlisted instance; no passwords on IRC. |
| `PRIORITY wcf <op> [instance-id]` | FR #6035 / #6041 SOAP client (`IWCFService` GetVersion / GeneralCompanies / ProcStart / ProcContinue / ProcEnd). Endpoint `{url}/wcf/wcf/Service.svc`. WS-Security Timestamp + UsernameToken (PasswordText); CredMan or passed-in secret. `InvalidSecurity` -> `wcf_security_rejected`. Direct + relay (console verb). No WINRUN / SDK / OData. Offline-tested against a fake SOAP server. |
| NETWORK / NETWORK diag [-WhatIf] | Isolated diagnostic worker (FR #5298 / docs FR #5301). UPDATE-class auth. Inventory hostname, ips[], ou (parent-container DN; FR #5587). Full data+log via DCCLISTEN same job id or IRC CONT. Unknown action/flag is `err … code=usage` + `DONE exit=2` (never PowerShell; FR #5614). |
| `LEGION {host|ip}` [-WhatIf] [-Profile fleet|client|workstation] | Isolated in-service installer (FR #5308 / #5309 / docs FR #5312 / FR #5594 / FR #5758). UPDATE-class auth. Preserves remote profile unless `-Profile` set; DONE/JSON report profile_before/after + installed_version + service. Default identity: Airc LocalSystem / computer account (`DOMAIN\\HOST$`). CredMan `PriorityAirc/LegionAdmin` is off-by-default (`AIRC_LEGION_USE_CREDMAN=1`). Log via DCCLISTEN same job id or IRC CONT (FR #5311). |
| EXTENSION install|status [-WhatIf] | Isolated worker: DC + GPO Priority-web-extension ForceInstall Chrome+Edge then LDAP fill-holes (FR #5290/#5291/#5292). Fill-holes: machine account first, then CredMan `PriorityAirc/ExtensionAdmin` on access-denied (FR #5364; fail closed `credman-missing`; never on IRC). DCC/CONT log (FR #5293). Default id cgmpadejahkaggjpffnhaoiafbnicgpa. No DC -> GPO fail closed |

## UPDATE (FR #77 / FR #5280) - shipped

Authorized PRIVMSG only (operators list; `bob-<machine>` when seeded - FR #3286, never arbitrary `bob-*`):

```text
PRIVMSG marchhare_console :UPDATE airc
PRIVMSG marchhare_console :UPDATE airc 0.1.20
```

- **Bare `UPDATE airc` (no version)** = latest GitHub Release airc MSI for `SimonBarnett/bobiverse` (sha256-checked). The console schedules Check **without** `-TargetVersion`; `Update-BobiverseService.ps1` calls `GET /repos/.../releases/latest` and selects the matching `airc-x.y.z.msi` + `.sha256` (FR #5280 / parent Success S3). FR #5353: if `/releases/latest` 404s (prerelease-only / `--latest=false` catalog), Check lists `/releases` and picks the newest semver tag with the product MSI (non-prerelease preferred), with short retries on transient 403/429.
- **Pinned `UPDATE airc x.y.z`** = `-TargetVersion` (API `/releases/tags/vX.Y.Z`). The release tag and MSI file version may differ (WiX ProductVersion); Check installs the release's product MSI when it is newer than installed `VERSION`. A pin may match **either** the release tag or the MSI version. Other pins log `target-version-mismatch` and do not install.
- Schedules **Check** mode of `Update-BobiverseService.ps1` with `-ForceCheck` (and optional `-TargetVersion` only when pinned).
- Detached helper (scheduled task / WMI) runs **Apply** later; the live airc process never invokes `msiexec`.
- **FR #5277 restart:** Apply `finally` always `Ensure-ServiceRunning` so msiexec-timeout / download-failed / stop-failed / rollback still leave the service Running. Console reconnect budget **120s**. Matrix: [airc-update-restart-matrix.md](./airc-update-restart-matrix.md).
- Reply (`UPDATE accepted status=scheduled ...` or `UPDATE skipped-pending ...`) is sent **before** the transport is stopped.
- Assets must be `https://github.com/SimonBarnett/bobiverse/releases/download/...`; foreign URLs are rejected (`asset-url-rejected`). FR #5345: if GitHub omits `browser_download_url` or only returns `api.github.com/repos/.../releases/assets/<id>`, Check rebuilds the allowlisted download URL from tag + asset name (still rejects foreign hosts).
- Pending / loop-guard / rollback / sha256 mismatch behaviour is owned by the updater (same as service-start self-update).
- **FR #5279:** each distinct Apply/Check failure class (`download-failed`, `msiexec-exit`, `msiexec-timeout`, `stop-failed`, `backup-failed`, `spawn-failed`, `updater-missing`, `asset-url-rejected`, `stale-pending`, ???) files one `kind:issue` on `SimonBarnett/bobiverse` via intake. `idempotency_key` = `airc-update-fail|{machine}|{product}|{tag}|{result}` so retries do not twin-flood. Title/body are redacted. `Set-Failure` and `schedule_fleet_update` both call this path. Local `state.json` counts are unchanged. FR #5494: Check clears leftover pending when `pending.tag` is already at or behind installed VERSION (`pending-already-installed`) and does not file `stale-pending`.
- Machine id: explicit `-MachineId`, then `AIRC_CONSOLE_MACHINE` / `BOB_MACHINE_ID`; hostname fallback must be conscious (Start-AircConsole warns).


## PRIORITY connect/status (FR #5284 / #5275) --- shipped

Authorized PRIVMSG only (same operators / live +o/+h as other console verbs). Instance URLs come from the allowlist only; passwords from CredMan only.

```text
PRIVMSG marchhare_console :PRIORITY status
PRIVMSG marchhare_console :id=aabbccdd PRIORITY connect example-dev
```

- Allowlist: `<ai root>\\airc\\config\\priority-instances.json` (example: `airc/config/priority-instances.example.json`). Schema and CAST IRON rules: [airc-priority-client.md](./airc-priority-client.md).
- Replies: `out id=<corr> seq=1 <json>` then `DONE id=<corr> exit=0|1` (multi-line; console service splits on newlines).
- Live Web SDK worker packaging is FR-B (#5283); unit/SelfTest path may use a mock connector that never echoes the password.

## Encoding policy

- Short ops: **plain text** (readable in Halloy / irc.log).
- Scripts / `$` / spaces: **base64** (`psb64` or PUT).
- Secrets: **never** clear IRC — local files or agentic-file SEAL (FR #7131: console receives FILE v1 tier S into `ConsoleHome/files/complete/`; frozen `airc.exe` mints `identity.json` and announces `AGPK v1` after NAMES sync).
- Large logs/MSI: HTTPS allowlist or path drop ??? IRC is control plane.

## CAST IRON ops notes

- Prefer `UPDATE airc` over free-form `msiexec` / `Restart-Service Airc` mid-playbook ??? the transport dies if you kill airc yourself.
- LocalSystem ConsoleHome must not be `C:\Users\Default\.airc` (see post-install ??8b).
- Reserved nick + wrong GUID ??? oper `PASSWD {machine}_console <guid>` then restart Airc.

## Large replies / flood (FR #4790)

Shell replies are capped at `SHELL_REPLY_MAX_IRC_LINES` IRC `out`/`err` lines. Oversized output ends with `err ... output truncated, N lines omitted; CONT id=<job> (FR #4794); file fetch / PUT (FR #4790); DCCLISTEN (FR #5003)` then `DONE`. Send `CONT id=<job>` or `RESUME id=<job>` (optional `offset=N`) to fetch the next page without re-running the command.

**FR #5003 / #5008 bulk DCC:** for large listings, prefer a reverse TCP/TLS stream instead of IRC lines. Before (or with) the command, the caller may PRIVMSG:

`DCCLISTEN id=<job> host=<ip> port=<n> token=<hex> [tls=0|1] [relay=<host:port>]`

An optional leading job frame `id=<job> ` before `DCCLISTEN` is accepted (FR #5531); bare `DCCLISTEN` is unchanged. Without that strip, `id=... DCCLISTEN ...` is treated as PowerShell.

**FR #5613:** unused offers expire after 60 s (handshake window) and the table is capped at 32. VERSION / STATUS / PRIORITY / UPDATE for that `id=` discard the offer so a later shell cannot reuse a stale host:port. Expired or evicted offers are logged.

`tls=` defaults to **1** (FR #5008). When the shell output exceeds the bulk threshold and a matching listen offer exists, the console connects **out** to that host:port (or to `relay=` when both sides are NAT'd), sends `token\n` + `u32be length` + body + `sha256\n` then waits for `ACK <sha256>\n` (FR #5612; TLS-wrapped when `tls=1`). No ack -> IRC fallback `dcc failed: no ack`. After ACK it replies on IRC with a short hint plus `DONE id=... exit=... bytes=N sha256=H via=dcc` (no body flood). **FR #5654:** the DCC send has its own bounded send timeout (default `AIRC_DCC_HANDSHAKE_TIMEOUT_S`, wall-clock join via `send_offer_payload_bounded`), separate from the shell run timeout — a receiver that accepts and never reads must not stall the job into `DONE exit=124` or omit the `dcc failed: ...; falling back to IRC` notice; command exit and CONT paging stay intact. If the handshake fails within a few seconds, it falls back to the IRC CONT path and emits `err ... dcc failed: ...; falling back to IRC` with the **next unused seq** immediately before `DONE` (FR #5065) ??? never `err seq=1` plus `out seq=1` (ConvertFrom-AircRemoteReply fail-closes on duplicate seq). Live MarchHare retest (FR #5069, tip `91648f9b`, job `b6782a52`): forced `DCCLISTEN` to closed port 1 yielded `err seq=50` then `DONE exit=0` with 50 unique seqs; `ConvertFrom-AircRemoteReply` parsed cleanly (evidence under `airc/docs/evidence/fr-5069-dcc-fallback-live-retest/`). `Invoke-AircRemote` helpers: `New-AircDccListenOffer`, `New-AircDccToken`, `Test-AircDccDoneSha256` (SelfTest covers them). Default TLS uses an **ephemeral** self-signed cert generated at runtime (cryptography; no private key in git). Override with `AIRC_DCC_TLS_CERT` / `AIRC_DCC_TLS_KEY`; lab-only plain with `tls=0`. Do **not** dump multi-KB base64 over PRIVMSG (Ergo fakelag will kill the console). Use `PUT` chunks / allowlisted HTTPS / a share for large files. The service paces PRIVMSG with a token bucket (`FLOOD_RATE_PER_S` / `FLOOD_BURST`); send failures force reconnect.

## EXTENSION (FR #5290 / #5293 / #5294) - shipped docs

Authorized PRIVMSG only (UPDATE-class: ops/half-ops; `update=off` refuses).

```text
PRIVMSG marchhare_console :id=aabbccdd DCCLISTEN id=aabbccdd host=127.0.0.1 port=7700 token=<hex> tls=1
PRIVMSG marchhare_console :id=aabbccdd EXTENSION install
PRIVMSG marchhare_console :id=aabbccdd EXTENSION install -WhatIf
```

- Default ForceInstall id: `cgmpadejahkaggjpffnhaoiafbnicgpa` plus `https://clients2.google.com/service/update2/crx` for Chrome and Edge.
- GPO happy path: `Priority-web-extension` at domain root (FR-B). Fill-holes: LDAP AD computers + remote registry (FR-C). Isolated worker (FR-A).
- **FR #5660:** fill-holes skips non-Windows hosts (Samba winreg that only fakes `SystemRoot`/`CurrentVersion`) as `skipped: not_windows` — never `state: present`. Presence requires the forcelist value id before `;` to equal the extension id.
- Log: DCCLISTEN same job id (`DONE ... via=dcc` + sha256) or IRC CONT. CAST IRON: no passwords on IRC or in the DCC body.

## NETWORK (FR #5301) - docs contract

Authorized PRIVMSG only (UPDATE-class: ops/half-ops; `update=off` refuses). Isolated worker (FR-A #5298). Inventory fields (FR-B #5299): `hostname`, `ips[]`, `ou` (parent-container DN, including `CN=Computers,...`; FR #5587).

```text
PRIVMSG marchhare_console :id=aabbccdd DCCLISTEN id=aabbccdd host=127.0.0.1 port=7700 token=<hex> tls=1
PRIVMSG marchhare_console :id=aabbccdd NETWORK diag
PRIVMSG marchhare_console :id=aabbccdd NETWORK diag -WhatIf
```

- Same job `id=` on DCCLISTEN and NETWORK. Success: short IRC accepted + `DONE ... via=dcc` (or CONT). CAST IRON: no secrets on IRC or in the DCC body.
- `shell=off` / not-op use the existing `DONE exit=126` exits. Worker fault must not stop Airc.

## LEGION (FR #5312) - docs contract

Authorized PRIVMSG only (UPDATE-class: ops/half-ops; `update=off` refuses). Isolated worker imports `airc_network_installer` (FR #3991). One hostname or IPv4.

```text
PRIVMSG marchhare_console :id=aabbccdd DCCLISTEN id=aabbccdd host=127.0.0.1 port=7700 token=<hex> tls=1
PRIVMSG marchhare_console :id=aabbccdd LEGION walrus
PRIVMSG marchhare_console :id=aabbccdd LEGION walrus -WhatIf
PRIVMSG marchhare_console :id=aabbccdd LEGION flamingo -Profile fleet
```

- Default identity is the Airc service LocalSystem. The remote host sees the source computer account (for example `WONDERLAND\\MARCHHARE$`) via Kerberos. That account must be in the target local Administrators group (GPO restricted groups or a Bob Fleet installers AD group). Access denied -> `reason=system-access-denied` plus that hint.
- **FR #5758:** preserve remote `airc-install.json` profile (or accept `-Profile fleet|client|workstation`); report `profile_before`/`profile_after` and warn on downgrade; after success include `installed_version` + `service` on JSON and DONE.
- CredMan `PriorityAirc/LegionAdmin` is retired as the default. Optional fallback only when `AIRC_LEGION_USE_CREDMAN=1` (workgroup targets). CAST IRON: no secrets on IRC or in the DCC body.
- Same job `id=` on DCCLISTEN and LEGION. WhatIf is dry-run (no remote install) and reports `identity=SYSTEM (HOST$)`.
- FR #5530: -WhatIf still probes MSI/PsExec when CredMan is missing; the DCC log includes msi, psexec, summary=dry-run, and a credman-missing failure row (live installs still fail closed before install_remote).
- FR #5655 / #5712 / #5737: PsExec is never MSI-bundled (Sysinternals license). Install/UPDATE deploys the official zip with pinned SHA-256 to `%ProgramData%\bobiverse\tools\PsExec.exe`. WhatIf/`ensure_psexec` use that copy or redeploy from the local cache (no verb-time network); fail `psexec-undeployed` when undeployed; `psexec-download-failed:<ExcType>` on extract failure (FR #5743).

## Identity for remote verbs (FR #5659 / #5711 / #5745 / #5802)

LEGION / EXTENSION / NETWORK pick **passed** (DCC `CRED id= via=dcc`) then **CredMan** then **SYSTEM**. See `bobiverse-airc-commands` CRED + LEGION / NETWORK sections. Never put passwords on IRC.

**CRED persist (FR #5802):** lasting LocalSystem CredMan write for Priority (and similar) targets. Prefer `CRED persist target=... via=https url=https://bob.ntsa.uk/...` when a one-time HTTPS drop is hosted; use `via=irc` (FR #5812 / #5826 / #5839) on boxes that only allow outbound 80/443/993 with no drop host (E2E `CRED-HELLO` / `CRED-SEAL` over the existing TLS IRC hop; drive seal+send with `Send-AircCred.ps1` / `airc_cred_send.py`, FR #5825; read HELLO via `CredHello.Token`, ear blanks drained `CRED-SEAL` outbox lines in place; MSI/hotpatch trees stage those scripts plus `airc_cred_irc.py` via `Pack-AircConsoleRelease.ps1`, FR #5829; allowlist resolves through `install_root` like PRIORITY when no path is injected); optional `via=dcc` when DCC works. Stage (`CRED ... via=dcc` without `persist`) stays memory-only.

Default CredMan targets are `PriorityAirc/LegionAdmin`, `PriorityAirc/ExtensionAdmin`, and `PriorityAirc/NetworkAdmin`. Override in `config/airc.json`:

```json
{ "credman_targets": { "legion": "PriorityAirc/LegionAdmin", "extension": "PriorityAirc/ExtensionAdmin", "network": "PriorityAirc/NetworkAdmin" } }
```

DONE and the DCC JSON log for all three verbs carry `identity=` / `account=` (FR #5745 closes the EXTENSION DONE gap). When CredMan is missing or unreadable, JSON includes `identity_reason` (`credman-missing:<target>` or `credman-read-error:<code>`) and airc-console.log gets one `identity-fallback` line (never the secret). Wrong passed or CredMan credentials yield `auth_failed` with no SYSTEM fallback.

NETWORK credentials bind ADSI/LDAP only (DNS resolution still uses the service token). Stage with `CRED id=<job> via=dcc` then `NETWORK` / `NETWORK ... cred=<job>`.
