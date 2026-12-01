# Jeeves admin (Ergo host)

**Chair / Ergo host:** resolve from config — `BOB_CHAIR_MACHINE` (see `bob_recycle.CHAIR_ENV`) or `JEEVES_CHAIR_HOST` (default `walrus` via `jeeves_chair_host`). **Do not hard-code a forever hostname in code or filings.** Legacy `needs-walrus` / `needs-ionos` / `require_machine: walrus|ionos` are aliases that fold onto that configured host (FR #8653 / #9680). **ionos is deprecated** as a live Ergo box.

Chair on the Ergo box: service **ircJeeves**, nick **Jeeves**, tree `<ai root>\jeeves`.

**FR #10096:** webhooks are service **BobWebhooks** (`Start-BobCallbackSupervised.ps1` on `127.0.0.1:7700`). IIS on bob.ntsa.uk proxies `/bob/v1/*` to that port, so it proxies to **BobWebhooks**. **ircJeeves** runs `jeeves.exe --chair-only` and does not bind :7700. Stopping or restarting **ircJeeves** leaves **BobWebhooks** up. Stopping **BobWebhooks** does not drop the chair IRC session. This split applies after the next `Install-Jeeves.ps1` on the chair host. It is not a live cutover by itself.
IRCd: **BobIrcd** → live root `<ai root>\ergo` (MSI stages `ergo\` then Install-BobIrcd).

**FR #9775 sparse CI:** `.github/workflows/build-jeeves-ircd.yml` sparse-checkouts `Fetch-Ergo.ps1`, its fetch helper, and `Install-BobIrcd.ps1`, stages `ergo.exe` plus the upstream `default.yaml` and `Install-BobIrcd.ps1`, and uploads artifact `jeeves-ircd`. The workflow does not list `jeeves/www`. It does not compile Ergo.

**FR #9777 !build:** `.bobiverse/build-jeeves-ircd.yml` (catalog seed, install `flamingo`) runs `Pack-BobIrcdPayload.ps1`. Artifacts are `ergo.exe`, `default.yaml`, and `Install-BobIrcd.ps1`. The recipe does not copy `jeeves/www` and does not pack the chair MSI.

## Checklist

1. Remove legacy **BobJeeves** from SCM (Install-Jeeves does this).
2. Place Ergo connect PASS at `<ai root>\jeeves\config\ergo.password` (public MSIs do not embed it).
3. Set ObjectName to the fleet user via `service.password` / `BOBIVERSE_SERVICE_PASSWORD` / `Complete-BobiverseServiceLogon.ps1 -Product jeeves`.
4. `Restart-Service ircJeeves` — expect `joined #bobiverse,#… as Jeeves`.
   A flat `<ai root>\jeeves` with no `.git` does not pick up `main` on that restart (FR #8493). Use a sparse git worktree or Apply the latest release so chair code such as `heal_false_needs_human_for_infra_soft` is actually on disk.
5. Wire git webhooks to `https://bob.ntsa.uk/bob/v1/github` (see `docs/webhooks.md`).

## Homes

| Role | Path |
|------|------|
| Chair | `~\.jeeves` (prefer Admin on Ergo host; else `<ai root>\jeeves\home-jeeves`) |
| Digest | `BOB_DIGEST_HOME=~\.bobiverse` |
| Logs | `<ai root>\jeeves\logs\stdout.log`, `stderr.log` |

Quiet MSI as LocalSystem must **not** bake `C:\Users\Default\.jeeves` into NSSM.

Home migration (`bob_home.migrate_legacy`) copies legacy `~\.agentic-irc-*` into `~\.jeeves` / `~\.bobiverse` once. Live `*.pos` files are skipped with other process state, but **outbox cursors are sealed** (FR #68): after copying `chair-outbox.txt` / `outbox.txt`, the migrator restores `*.pos` from the old home when present, otherwise writes pos = file size so the chair does not replay thousands of old GIT lines and starve `SAMODE` / ChanServ LIST. The outbox drain also caps lines per tick and runs ChanServ/+o before drain.
**FR #9872 (+o / ChanServ retry):** after restart, chair retries SAMODE and ChanServ OP with exponential backoff (dual path after the first miss) and escalates chanserv-sync timeout backoff; it never stops retrying. Command replies are not gated on holding +o (ear/monitor principals). Live SAMODE stick / install proof: ``require_machine=walrus``. Pair with FR #9871 cmd-trace stall monitor.


## Operator commands (IRC)

- `!register <machine>` — ChanServ REGISTER `#{machine}` (+o/+h in #bobiverse; FR #4008)
- `!unregister <machine>` — inverse: ChanServ UNREGISTER, drop roster, PART shop (+o/+h; confirm/dry-run; FR #4008)
- `!recycle jeeves` — restart `ircJeeves` only (not BobIrcd)
- `!recycle <machine>`, `!list`, digest / GIT / chair-outbox — existing chair surface

## DPAPI pitfall

Admin-sealed `identity.json` under LocalSystem → `CryptUnprotectData failed`. Prefer fixing ObjectName. Interim: park as `identity.json.admin-dpapi.bak` so LocalSystem mints a fresh identity (SEAL key changes).

## Skill-dag MCP on the chair install (FR #9136)

Every Jeeves pack/install ships `scripts\skill_dag_mcp.py` (+ `skill_dag_index.py`, `skill_dag_bound.py`) under the install root and writes `<InstallRoot>\.cursor\mcp.json` with a skill-dag stdio server:

- `command` = install python
- `args` = `<InstallRoot>\scripts\skill_dag_mcp.py --root <InstallRoot>\.grok\skills`

Do not borrow `C:\ai\bob\scripts\skill_dag_mcp.py`. After Install/Sync, smoke:

```powershell
python <InstallRoot>\scripts\skill_dag_mcp.py --root <InstallRoot>\.grok\skills --once status
```

Expect `node_count` greater than 0 when skills are present. Monitor refreshes the tracking board, then re-runs `--once status`.

## Related

- Skill: `.grok/skills/bobiverse-jeeves/SKILL.md`
- Webhooks: `docs/webhooks.md`
- Post-install: `docs/post-install.md`

## !build (FR #4006 / #8490 / #8770)

Ops: bare `!build` lists the numbered catalog (digest-home `builds-catalog.json` first, then chair home; HTTP GET `/bob/v1/builds` only when both empty). List rows: name, repo, install, `version=next:Y` (or fixed), ref — each <= 400 bytes; `yml`/`dep`/`output` appear in dry-run. `!build n [version] [ref]` queues a deterministic BUILD from that entry's `yml` path (no agent): suites → pack → export to `output` → reinstall on `install` (machine or `fleet` via `registered-machines.json`). Blank version → next patch of latest numeric `vX.Y.Z[.W]` tag (no tags / tag lookup failure → refuse and ask for an explicit version). Explicit `<version>` must be numeric `x.y.z` or `x.y.z.w` (#4186). Default ref is entry ref or `HEAD`. Bare `!build status` lists running builds; bare `!build cancel` frees all (ops, FR #6715). `!build help` prints the two canonical usage lines. `dep` is documentation only. Old `!build owner/repo` form is refused. Preflight still checks the installed recipe (not a custom catalog path). Use `!build dry-run n` to validate.

## !installtest (FR #4026 WP3)

Ops: `!installtest <owner/repo> <version> [tag]` runs optional INSTALL-TEST from recipe `install_test` (msiexec + post-checks). Use `!installtest dry-run` to validate. Live msiexec on the recipe `install_test.machine` (fold-aware). Failures file `release-blocker` issues via the WP2 filer path.
