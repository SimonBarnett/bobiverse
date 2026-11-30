# FR #10028 — live HR Smith tabula prepare via airc relay

**Seat pin:** `require_machine=marchhare` (hard pin in `gitclaim`; airc host with live `priority-instances.json` + CredMan).

**Instance:** `hrs-dev-live1` (HR Smith tabula password auth; secrets stay on marchhare only).

## Preconditions (on marchhare)

1. Airc service running; `priority-instances.json` live allowlist includes `hrs-dev-live1` with `credentialTarget` in CredMan (never put the password on IRC).
2. Vendored priority-mcp CLI from FR #10026/#10027 on the install tip.
3. From the driving box (ear with outbox to `marchhare_console`): `Assert-BobiversePasswordsSeatAccess.ps1` under the same principal as `ircBob` if needed (FR #10881).

## Live proof (relay)

```powershell
cd <ai root>\airc
.\scripts\Invoke-AircPriorityPrepareLiveProof.ps1 `
  -MachineId marchhare `
  -InstanceId hrs-dev-live1 `
  -FormName WWWSHOWCUST `
  -Outbox <bob home>\outbox.txt `
  -ReplyFile <bob home>\airc-replies.jsonl `
  -EvidenceDir .\docs\evidence\fr10028-hrsmith-tabula-prepare-relay
```

Expected: `prepare-relay-result.json` with `{ "ok": true|false, "errors": [...], "runner": "cli", ... }` and **no** password or CredMan material in the file or IRC transcript (redaction tests in `test_fr10028_priority_prepare_relay_redact.py`).

## Operator artifact for DONE

After a successful live run, commit or attach `prepare-relay-result.json` (redacted) under this folder and note the correlation id + exit code in the PR evidence block. CI does not run the live path.