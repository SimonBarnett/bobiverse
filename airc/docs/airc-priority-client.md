# Airc Priority Client (allowlist + PRIORITY connect/status)

**Priority is optional (FR #5960).** Airc installs, starts, and runs CMD/UPDATE/CRED/LEGION/EXTENSION/NETWORK/DCC with no Priority product, no live `priority-instances.json`, and no Priority SDK. PRIORITY verbs then return `reason=priority_not_installed` (no crash, no FR #5775 intake). Live `config/priority-instances.json` with at least one instance (or `AIRC_PRIORITY_ALLOWLIST`) opts Priority support in; empty `instances: []` is treated as absent (`priority_allowlist_empty`). Schema field errors (e.g. missing `credentialTarget`) stay distinct from `priority_not_installed`. The shipped `priority-instances.example.json` is docs/tests only.

Parent vision: [feature-request-airc-priority-client-2026-10-31.md](./feature-request-airc-priority-client-2026-10-31.md) (Success **S1** / **S2** / **S6**).

Issues: FR-A schema [#5275](https://github.com/SimonBarnett/bobiverse/issues/5275); FR-C verbs [#5284](https://github.com/SimonBarnett/bobiverse/issues/5284). FR-B live Web SDK packaging remains [#5283](https://github.com/SimonBarnett/bobiverse/issues/5283) (SelfTest uses a mock connector until then).

## Allowlist schema (FR-A)

Live file (not in git): <ai root>\airc\config\priority-instances.json

Shipped example (no secrets): airc/config/priority-instances.example.json

Root object:

```json
{
  "instances": [
    {
      "id": "example-dev",
      "url": "https://prioritydev.example.invalid",
      "company": "live1",
      "user": "api-user",
      "credentialTarget": "PriorityWeb/example-dev",
      "sqlServer": ".\\PRI",
      "systemDb": "system",
      "prepDir": "E:\\priority\\system\\prep"
    }
  ]
}
```

Required per instance: id, url (must be https://), company, user, credentialTarget (Windows CredMan generic target). Optional: sqlServer, systemDb, priorityRoot (Priority install root), prepDir, tabulaIni (default ``tabula.ini``), language, authAudience, wcfAppId, wcfAppKeyTarget (CredMan; never the appkey itself). **`prepDir` is an optional override** for `PRIORITY prepare` (absolute `.prp` folder, e.g. `E:\priority\system\prep`). When unset, prepare derives `<priorityRoot>\system\prep`, then `tabula.ini` Priority Directory, then `PRIORITY_PREP_DIR` / `PRIORITY_ROOT` (FR #5943). Reply includes `prep_dir` + `prep_dir_source` (`override`|`derived`). If derivation fails (and no valid override), `reason=prep_dir_missing` with `prep_dir_tried` --- never a false `prp_unchanged` (FR #5932 / #5937).
 FR #5946 / #6003 / #7130: `PRIORITY prepare form|report|procedure <ENAME>` selects the exact T$EXEC type (form uses `FORMPREPDRCT2`; report/procedure use `REPPREPDIRECT2`); untyped `prepare <ENAME>` remains procedure-only. **CAST IRON:** do not run `WINACTIV`, `formprep.exe`, or interactive `FORMPREP` from airc LocalSystem **Session 0** — the GUI hangs, EXECPREPLOCK never advances, and the shell times out (exit 124). Default `PRIORITY prepare form` still uses WINRUN on an interactive session; in Session 0 it fail-closes `reason=session0_gui` + DONE (no orphan winactiv). `schtasks /IT formprep.exe` is not a Form Prep: LastResult 267011 means the task has not run, so EXECPREPLOCK and the prep stamp stay unchanged. The Session 0 refusal also sets `err=schtasks_it_not_attached` (FR #8349 / #8352). Use `PRIORITY prepare-form`. Supported airc path: `PRIORITY prepare-form <ENAME>` (Web SDK `run-formprep-via-eform.mjs` + CredMan; password in env only, never IRC). Same honesty gates: `EXECPREPLOCK.UPD=N` and typed prep artifact mtime. Unscoped FORMPREP is refused (`ename_missing`) (FR #6017). WINRUN argv-password remains opt-in (FR #6019). On SDK failure the reply keeps `reason=sdk_not_ok` and a short secret-free `sdk_reason` (FR #5994). Never SQL-fake `UPD`.

 **FORM-PREPARE naming (FR #8142):** the Priority menu a human uses is labelled **FORM-PREPARE**. It launches the interactive program `FORMPREP` (the `WINACTIV -P FORMPREP <ENAME>` path); its direct, Session-0-safe twin is `FORMPREPDRCT2`. The verb's `ENAME` is the **form** name (e.g. `TRANSORDER_T`), never the menu label or the program name; `FORM-PREPARE` / `FORMPREP` passed as an unscoped ename/name is refused (never run as a generic op). After a dictionary `FORMCLTRIGTEXT` change, an agent prepares the form itself with `PRIORITY prepare-form <ENAME>` (Session 0, Web SDK + CredMan) or `PRIORITY prepare form <ENAME>` (interactive session); it must not ask a human to Form-Prepare over AnyDesk. Honesty gates stay `EXECPREPLOCK.UPD=N` + typed prep artifact mtime (newest of `d{T$EXEC}.prp` / `d{T$EXEC}.p`, or the site-equivalent prep artifact). On older on-prem trees whose `EXECPREPLOCK` lacks the `UPD` / `LASTPREPDATE` / `ENAME` columns, type resolution still works (it reads `T$EXEC` only) and the lock gate fails closed rather than fabricating a prepared signal.

Loader rules (airc/scripts/airc_priority.py):

- Live Priority only: `config/priority-instances.json`, `AIRC_PRIORITY_ALLOWLIST`, or an explicit override (FR #5960). The shipped `priority-instances.example.json` is documentation/tests only and never enables live PRIORITY verbs. Form walk uses the same live resolver (FR #5535).
- Fail closed when missing, empty instances, unknown id, non-https URL, or duplicate id.
- Reject any JSON key whose name contains pass or is secret / token / pwd (CredMan only).


## PRIORITY verbs (FR-C)

Authorized PRIVMSG to {machine}_console (same ops/+h auth as other console verbs):

```text
PRIVMSG marchhare_console :PRIORITY status
PRIVMSG marchhare_console :PRIORITY status example-dev
PRIVMSG marchhare_console :id=aabbccdd PRIORITY connect example-dev
```

- PRIORITY status - list allowlisted instance ids.
- PRIORITY status <id> - public identity fields (url/company/user/credentialTarget; never the password).
- PRIORITY connect <id> - CredMan fetch for credentialTarget, then connect. Until FR-B ships the Node Web SDK worker, SelfTest/unit path uses mock_connect (non-empty password required; password never echoed).
- PRIORITY wcf GetVersion|GeneralCompanies|ProcStart|ProcContinue|ProcEnd [instance-id] [k=v] (FR #6035 / #6041 / #6047 / #6054): SOAP 1.1 ``IWCFService`` to ``{url}/wcf/wcf/Service.svc`` (optional ``wcfUrl`` / ``wcfPath``). Wire ops match priority-web-sdk: ``GetFileVersion``, ``GeneralCompaniesMob``, ``ProcStartMob`` / ``ProcContinueMob`` / ``ProcEndMob`` (legacy names are aliases). Every call sends PriorityNS headers (Language/Hostname/WinUser/UtcOffset/Environment/SilverLight/OtherInfo) then ``wsse:Security mustUnderstand=1`` with ``wsu:Timestamp`` (Created/Expires UTC, 5 min) plus PasswordText UsernameToken. Username is ``user\\ttabula.ini`` (optional ``tabulaIni`` / ``authAudience``). ``a:InvalidSecurity`` maps to ``wcf_security_rejected``. A non-2xx HTTP status with a valid ``<Op>Result`` and no Fault is still ``ok:true`` (HR Smith returns 400 on success); keep ``http_status``. Fault keeps soap_fault; empty or unparsable non-2xx is wcf_http_error with http_status (FR #6051 / #6421 / #6058). Mob results are base64-decoded: GetFileVersion → ``version``; GeneralCompanies → compact ``companies`` DNAME list + ``count`` (``full=1`` keeps more of the decoded payload). Empty GetFileVersion/GeneralCompaniesMob bodies are self-closing. SOAPAction is the HTTP header only --- no WS-Addressing (FR #6056). Oversized WCF replies drop ``raw`` then ``fault_string`` so ``ok`` / ``error`` / ``http_status`` / ``fault_code`` / ``version`` / ``companies`` stay visible. ``PRIORITY wcf prepare form <ENAME> <instance>`` (FR #6060 / #6073 / #6079) accepts an optional job id (when omitted the runtime mints an eight-character hex id so the job log is always written), opens EFORM with the ``$FormStartMobAsync`` field list, filters ``ENAME`` through ``FormQueryDlgExecuteMob`` (numeric column id, ``ic``, ``queryname``, parent ``top``), reads rows from ``Form[0].RT[].FV``, jumps to that row index, then ``FormActivateMob`` (``statexml`` + ``before``) and ``ProcStartActivateMob`` of FORMPREPDRCT2 with ``Form[0].Activate[0]`` table/link/linkid and ``avoidmessages`` false. ``statexml`` is the ``$ToStringData`` memento of ``Form[0].Position[0].session``, passed on every follow-up. The step loop reads ``Procedure[0].step`` / ``session`` (``ProcNewReportMob``, ``ProcAskPrintOKMob``, ``ProcWarningOKMob`` warnings 0, ``ProcClientContinueMob`` base64 JSON). Exactly one row whose ``ENAME`` equals the target, else ``ename_mismatch`` / ``ename_not_unique``. Any generic op whose ``ename=`` or ``name=`` is FORMPREP, FORMPREPDRCT, FORMPREPDRCT2, REPPREP, REPPREPDIRECT2 or PROCPREP is refused locally (``use_prepare_verb``, no SOAP). That includes ProcStart, ProcStartActivate, and ProcNewReport. ProcNewReport / ProcNewReportMob are not on the generic allowlist, because that body starts a run of the named program. Other generic ops are the read set (GetFileVersion, GeneralCompaniesMob) plus proc-session ops; Form* and a non-prepare ProcNewReport on the generic verb are ``wcf_readonly``. ENAME is ``^[A-Z0-9_]{1,20}$``. Step cap 40 then ``ProcKillProcessMob`` (``step_limit``). FORMPREPERRS is queried with an ENAME filter for the named form; only rows whose ENAME equals that form count. A count above zero is ``ok:false`` with ``prepare_errors``, ``errs``, and ``rows`` (unparsed read = ``errs_unknown``). Unknown steps ``ProcKillProcessMob`` then ``ProcEndMob`` / ``FormExitFormMob`` in finally. The job log is ``jobs/<id>/wcf-prepare.json`` under AIRC_HOME, else AIRC_CONSOLE_HOME, else the temp fallback, including validation failures, unknown-instance, priority_not_installed, the server activation link and the row ENAME. A failed write sets ``log_write_failed`` and leaves a more specific error in place. The IRC ``DONE`` id is that same id. Reply is ``ok/ename/steps/last_type/last_message/errs`` and, when the error form was read, ``rows``. Shared client: ``direct`` (agent/SaaS) and ``relay`` (airc console on LAN). No WINRUN, no ``priority-web-sdk`` at runtime, no OData. The vendored ``sdk/priority-web-sdk/index.js`` is a test fixture and is left out of the release pack. Live proof against a customer host stays [#6026](https://github.com/SimonBarnett/bobiverse/issues/6026).
- **Vendored priority-mcp thin WCF CLI (FR #10026):** bytes under ``airc/priority-worker/vendor/priority-mcp/`` with ``PIN.json``. Console-only launch via ``airc_console.run_priority_mcp_wcf_cli`` or worker ``wcf-cli --from-airc`` (explicit flag; ambient ``AIRC_PRIORITY_OWNED`` is not enough). Node required (`AIRC_PRIORITY_NODE` / ``NODE_EXE``). Password via CredMan into child env only. **PRIORITY IRC verbs are unchanged** until [#10025](https://github.com/SimonBarnett/bobiverse/issues/10025); direct SOAP ``PRIORITY wcf`` remains the shipped IRC path.
- Bare `PRIORITY` (or an unknown sub-verb) is usage, not a shell command (FR #5533): `err id= seq=1 code=usage PRIORITY connect|status|prepare|formStart|subform|getRows|wcf` then `DONE id= exit=2`.
- Missing live allowlist (FR #7132): `err id= seq=1 code=not-configured reason=priority_not_installed` then `DONE id= exit=2` --- never PowerShell `CommandNotFound`. Copy `config/priority-instances.example.json` to `config/priority-instances.json` and store the web password in CredMan at `credentialTarget` (generic credential; never on IRC). Drive with `Invoke-AircRemote -Action Priority -Text 'status'` (not `-Action Command`).

### Classic self-hosted Test (FR #8348)

PRIORITY prepare-form <ENAME> and PRIORITY prepare form <ENAME> both return reason=priority_not_installed (exit 2) when the host has no live allowlist. The shipped example file does not enable verbs.

1. Copy config/priority-instances.example.json to config/priority-instances.json on that install.
2. Set id, url, company, user, sqlServer, systemDb, priorityRoot, and credentialTarget. Do not put a password in the file or on IRC.
3. Store the web password in Windows Credential Manager as a generic credential whose target name is credentialTarget.
4. Send PRIORITY prepare-form <ENAME> (Web SDK). Do not use PRIORITY prepare form from LocalSystem Session 0: that path is WINRUN and fail-closes reason=session0_gui.
5. Honesty gate: success only when the runner is ok, EXECPREPLOCK.UPD is N, and the prep artifact mtime advanced. A dictionary edit alone does not move LASTPREPDATE.

A worker seat does not write the live allowlist. The operator on the classic host does. Until that file exists, prepare-form stays priority_not_installed.

### Thin CLI default switch gate (priority-mcp FR #849)

Do not change airc prepare **defaults** to the vendored thin CLI until priority-mcp is **tagged** and bobiverse has **vendor-bumped** `airc/priority-worker` to that SHA (bobiverse #10026). Only then may #10029 retire SOAP/WINRUN as the default path. Operator checklist (tag → vendor → flip default): [airc-vendor-bump-before-prepare-default-checklist.md](https://github.com/SimonBarnett/priority-mcp/blob/main/docs/airc-vendor-bump-before-prepare-default-checklist.md).

- Fixture walks return `form-not-found` with the requested form, or `subform-not-found` with the form and path (FR #5837). Unreadable or invalid fixtures return `fixture-miss`. These failures use the shared #5775 intake helper and end with `DONE id= exit=2`, without exposing Python exception types in the reply.

Reply framing matches FR #75. Each reply is one `out` line within **350 UTF-8 bytes** (same budget as shell `IRC_SAFE_PAYLOAD`) followed by `DONE` (FR #5616). Echoed instance tokens in unknown-instance errors are shortened with ASCII `...` so the reason stays visible. Oversized replies drop optional detail first (`prep_dir_tried`, `prep_dir`, `sdk.errors`, mtimes, walk `rows`, …) so a real `ok:true` prepare keeps `ok` / `reason` / `exec_id` / `prep_file` / `prep_dir_source` and exit `0` (FR #5993), and a real `ok:true` form walk keeps `ok` / `form` / `table` / `columns` / `count` (FR #6018). Full walk rows are written to `<AIRC_HOME>/jobs/<id>/walk.json`. Only an unshrinkable `ok:false` falls back to compact `{"ok":false,"action":...,"error":"reply-too-large","bytes":n}` with exit `1` (never character-slices JSON mid-document). Form walk selects the company table from the Priority dictionary (`EXEC.TNAME` / `COLUMNS.TNAME`), not by assuming table==form name.

```text
out id=<corr> seq=1 {"action":"connect","company":"live1","ok":true,...}
DONE id=<corr> exit=0
```

shell=off still runs PRIORITY (FR #7132: control-plane like STATUS). Missing allowlist is `code=not-configured` exit=2, not `shell-disabled`.

### CredMan + receive-loop isolation (FR #5526)

- Default CredMan path is native `CredReadW` via `airc/scripts/airc_credman.py` (no PowerShell / Add-Type subprocess). A missing target returns `credman-missing` in milliseconds (exit 1). LEGION / EXTENSION reuse the same helper through `read_legion_credman`.
- Live service binds `priority_reply_send` so `PRIORITY connect` runs CredMan + connector on a worker thread; the IRC receive loop keeps serving other commands. Wire shape is unchanged (no accept line; exactly one `DONE id=`).

## CAST IRON secrets

- Never put Priority passwords on IRC, in logs, intake, harvest, or git.
- Never invent a web URL / company outside the allowlist.
- CredMan only for the web user password.

## MSI / client allow-list (FR-G / #5288)

Default **on** for both `AIRC_PROFILE=client` and fleet. Not a separate MSI Feature and not opt-in.
Client `Remove-BobiverseAircClientExtraPayload` keeps `airc\priority-worker\*`, `scripts\airc_priority.py`, and `scripts\airc_credman.py` so the in-service Priority module is not stripped.
