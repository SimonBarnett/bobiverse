# FR #10559 — flamingo tip bob-tray + bob-worker hotpatch (2026-11-29)

Parent digest: [#10549](https://github.com/SimonBarnett/bobiverse/issues/10549) (flamingo bob tip catch-up).

## Reported operator actions (intake `in_8cff8aa5e17b461b`)

Machine: **flamingo**. Tray and worker were hotpatched to local tip builds; ear catch-up and MANIFEST alignment remain under the digest children.

| Component | Reported SHA-256 | Notes |
|-----------|------------------|-------|
| `bob-tray.exe` | `f9e18e80fc22bb3450538081af477278b6df200704df84ab873913abcc3f31a9` | Built via `Build-BobDialogs.ps1`; source `da336cac` |
| `bob-worker.exe` | `4fff4385ed48c66898620b043163a702e0eaac235e67cd2dd927cfb9d3773f59` | `C:\AI\bob\worker` + LocalAppData run copy |
| Backup | `C:\AI\bob\_hotpatch_20261129-233555-flamingo-tray-tip` | Operator rollback path |

Stopped prior worker seats on hash `1bfc11cbe1ac`; tip-hash workers reported running.

## Product fix in this FR

`Start-BobFleetTray -ForceNew` from an agent shell could match and **Stop-Process** the caller (command-line substring match on tray script names). This FR hardens `Get-BobTrayPriorProcessHits`:

- Exclude `$PID` and its WMI ancestor chain.
- Match only host-shaped tray processes (`bob-tray.exe` under install `tools\`, or `powershell`/`pwsh` with `-File` to `Watch-BobTray.ps1`, `_Watch-BobTray-*.ps1`, or `Start-BobTray.ps1`).
- `Start-BobTray.ps1` prior sweep skips tray parents that still have TipForm seat children (FR #9205).
- Generated seat wrapper sweep (`Ensure-BobSystraySeatWrapper`) unchanged: excludes its own `$PID` and matches only `-File` Watch paths. WMI `Win32_Process.Create` for detached wrapper start (per `post-install.md`).

Operator workaround on flamingo: **Win32_Process.Create** to start the tray when `Start-BobFleetTray -ForceNew` from the agent shell self-killed.

## Checks (this seat / PR)

- `bob/tests/test_fr10559_tray_selector_no_self_kill.py` — synthetic `-Procs` matrix (no live `Stop-Process`).
- `bob/tests/test_fr9526_lifecycle_hashtable_try_parse.py` — still green (no `try` as hashtable value).

## Could not / did not

- Did not compare reported tray/worker hashes to CI artifact `.sha256` on flamingo from this seat.
- Did not confirm local builds are byte-equal to `build-bob-tray` / `build-bob-worker` artifacts on `main`.
- Did not record live `ircBob` PID or running FR jobs after hotpatch.
- Did **not** complete digest #10549: ear CI install (#10558), full provenance alignment, or monitor green on flamingo (children #10550/#10551/#10552 track those).