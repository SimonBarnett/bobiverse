# Airc Priority worker (in-service)

FR #5283 / FR #5905 / FR #5948 / FR #5960. This folder is the **service-owned** Priority Web SDK worker layout. Priority is optional: hosts without a live allowlist never load this worker at startup; PRIORITY verbs refuse with `priority_not_installed`.

- Path: `<ai root>\airc\airc\priority-worker\` after pack (next to `airc.exe`)
- Invoke only from the Airc Priority module (`AIRC_PRIORITY_OWNED=1` or `--from-airc`)
- No `PriorityClient.exe` and no agent `drop\` one-off clients

## Node SDK (FR #5905 / #5913 / #5946 / #5948)

Pack stages:

- `sdk/run-repprep-via-exec.mjs` --- EXEC procStart walk for report/procedure prepare (REPPREPDIRECT2); used on legacy path with ``AIRC_PRIORITY_PREPARE_LEGACY=1`` (FR #6003 / #10029)
- `sdk/run-formprep-via-eform.mjs` --- manual EFORM/formStart FORMPREPDRCT2 walk (exactly-one equal-ENAME); console uses vendored CLI by default; `PRIORITY prepare-form` uses this mjs (FR #6108 / #10027)
- `sdk/run-formwalk-readonly.mjs` --- opt-in SDK walk (`AIRC_PRIORITY_FORM_VIA_SDK=1`); default live walk is sqlcmd (FR #5991)
- `node_modules/priority-web-sdk` (+ transitive deps) via **always** `npm ci --omit=dev`
  at pack time (FR #5913: never skip when a stale `node_modules` is already present)

Resolver order (see `airc_console._priority_prepare_exec`): default prepare uses the vendored
**priority-mcp** CLI (FR #10027 / #10029). Legacy **form** WINRUN + EXEC SDK: ``AIRC_PRIORITY_PREPARE_LEGACY=1``. Retired default **form** WINRUN
(`WINACTIV -P FORMPREP <ENAME>`, FR #6017)
(`priorityRoot/bin/WINRUN.EXE`, override `AIRC_PRIORITY_WINRUN` / `winrunPath`). Default
report/procedure use `sdk/run-repprep-via-exec.mjs`. Manual `run-formprep-via-eform.mjs` requires exactly one EFORM row whose ENAME equals the requested form (FR #6108); console never selects that path via env.
`AIRC_PRIORITY_FORMPREP_MJS`). No `drop\` path.

Form-walk default (FR #5991): `airc_console._priority_sql_formwalk` via sqlcmd (`-E`) against
`sqlServer` + company DB table named like the form. No `priority-web-sdk` / `formStart`.
SDK mjs only when `AIRC_PRIORITY_FORM_VIA_SDK=1` (`_priority_sdk_formwalk`).
Fixture (`fixtures/form_walk.json`) only when console `priority_fixture` / env `AIRC_PRIORITY_WALK_FIXTURE` / kv `fixture|selftest` is set.

### Node runtime

- Default: `node` on PATH, or `AIRC_PRIORITY_NODE` / `NODE_EXE` absolute path.
- When node is missing: prepare / form-walk returns `ok=false reason=node_missing` (not a hang).
- Password: `PRIORITY_SDK_PASSWORD` env into the child only; never argv / IRC / logs.
- Walk (FR #5916 / #5927): bind one preferred name field (ENAME / Entity Name / NAME);
  if `--name` is set and no field binds, fail with `name_field_missing` (do not submit empty EditFields).
  Message steps prefer `messagetype` over `/error/i` on the text.
- Form walk (FR #5948): read-only only (no activateStart / FORMPREP). Expected errors
  (`form-not-found`, `no-access`, `subform-not-found`, …) reply on IRC and do not intake;
  genuine crashes (`sdk-fault` / uncaught) still intake.
- FR #5994: prepare SDK failures return a short `sdk_reason` (`stage:type message`) on the
  IRC reply. Formprep dumps go under `AIRC_HOME|AIRC_INSTALL_ROOT|OS tmp`/tmp/airc-formprep/sdk-run
  (never fixed `C:\Priority\tmp`). `--url` / `--user` / `--company` are required (no customer defaults).

### Local npm

```text
cd airc/priority-worker
npm ci --omit=dev
```

`package-lock.json` is committed; `node_modules/` is produced at pack (or locally for live tests).

## Vendored priority-mcp WCF CLI (FR #10026)

Pin: `vendor/priority-mcp/PIN.json` (`SimonBarnett/priority-mcp`, commit + per-file SHA-256).
Entry: `bin/priority-wcf.mjs` (Node). Upstream `scripts/Read-CredmanTarget.ps1` is vendored as
`credman/Read-CredmanTarget.ps1` so the MSI classifier does not remap a `scripts/` path segment.

Refresh: check out the pinned upstream SHA, copy `v2/apps/priority-saas-wcf` (relocate CredMan PS1 as
above), regenerate `PIN.json` hashes, run `airc/tests/test_fr10026_priority_mcp_vendor_pin.py`.

Launch: console-only via `airc_console.run_priority_mcp_wcf_cli` or worker `wcf-cli --from-airc`
(not wired to PRIORITY IRC verbs; see #10025).

## Hotpatch overlay (FR #6109)

Pack-box verify: `airc/scripts/Invoke-AircHotpatchVerify.ps1` (never `$t`/`$T` --- they are one variable).
Overlay: `airc/scripts/Invoke-AircPriorityHSwap.ps1` copies the pack then **prunes** target files not in the pack (removed `sdk\priority-web-sdk` must not remain). PackRoot and TargetRoot must be distinct and must not nest (refuse before copy).
