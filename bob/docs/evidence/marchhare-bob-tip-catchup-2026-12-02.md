# FR #12193 — marchhare bob tip catch-up (2026-12-02)

Monitor: `install_provenance_lag` fingerprint `install_sha_behind_tip:marchhare:148` (manifest `7b0817bcea2f` vs tip `09f556f8235a`).

## Operator actions (on **MarchHare**, elevated admin)

1. Confirm duplicate ear: two `bob-ear.exe` PIDs were reported 2026-12-02; prefer `Restart-Service ircBob` (not arbitrary `Stop-Process`) until a single ear child remains (FR #9743).
2. Dry-run plan (JSON last line on stdout):

```powershell
powershell -NoProfile -File C:\ai\bob\scripts\Install-BobFleetTipCatchUp.ps1 -InstallRoot C:\ai\bob
```

If the wrapper is not on the install yet (lag), call the inner script with `-SkipEnsureSeatsOff`:

```powershell
powershell -NoProfile -File C:\ai\bob\scripts\flamingo\Install-FlamingoBobTipCatchUp.ps1 -InstallRoot C:\ai\bob -SkipEnsureSeatsOff
```

3. Apply when DryRun `ok=true` and CI artifacts resolve:

```powershell
powershell -NoProfile -File C:\ai\bob\scripts\Install-BobFleetTipCatchUp.ps1 -InstallRoot C:\ai\bob -Install
```

4. Verify: `jeeves\scripts\Test-JeevesMonitorInstallProvenanceLag.ps1` EXIT 0 on marchhare (`behind_n` &lt;= 50).

## Evidence from intake (2026-12-02)

- `git fetch origin main` in `C:\ai\bob` failed: cannot open `.git/FETCH_HEAD` (permission denied).
- Worktree HEAD ~98 behind local `origin/main`; MANIFEST/provenance 148 behind tip.

## Product note (this FR)

`bob/scripts/Install-BobFleetTipCatchUp.ps1` forwards to FR #10550 and auto-skips `Ensure-FlamingoSeatsOff` on non-flamingo machines. Closing #12193 still requires the live install receipt on marchhare (monitor green).