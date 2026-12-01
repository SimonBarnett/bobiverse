# AIRC-CS-06: status helper for the .NET Airc service after hide

**GitHub:** [SimonBarnett/bobiverse#11051](https://github.com/SimonBarnett/bobiverse/issues/11051)

## Goal

After the redesigned hide from [#11024](https://github.com/SimonBarnett/bobiverse/issues/11024), `Invoke-AircServiceControl.ps1 status` targets the .NET SCM name from [#11049](https://github.com/SimonBarnett/bobiverse/issues/11049) (`AircNet`). Fleet `start` / `stop` / `restart` stay on Python `Airc`.

## CLI

```powershell
powershell -NoProfile -File <ai root>\airc\scripts\Invoke-AircServiceControl.ps1 status
```

Success shape: `RUNNING via=<direct|get-service|system>` with exit 0. `ACCESS_DENIED` or exit 5 is a failure (including masked `UNKNOWN` when the underlying `sc.exe` query returned 5).

Optional `-ForceSystem` uses the scheduled-task SYSTEM fallback. Optional `-QueryName` overrides the status SCM name (install post-hide verify uses `-QueryName Airc` on the Python fleet service).

## Lab acceptance (disposable VM)

1. Install or register `airc-service-net.exe` as `AircNet` (or the name locked in `ServiceCli.DefaultServiceName`).
2. Apply the [#11024](https://github.com/SimonBarnett/bobiverse/issues/11024) hide SDDL via `Set-BobiverseAircServicesMscHide` on the fleet-visible service as required by the cutover plan.
3. Independent SYSTEM task: `sc.exe query AircNet` must show `STATE : 4 RUNNING` (SID `S-1-5-18`).
4. Helper: `Invoke-AircServiceControl.ps1 status -ForceSystem` must print `RUNNING via=system` with exit 0.
5. Repeat without `-ForceSystem` and record the via source.
6. `ACCESS_DENIED`, exit 5, `UNKNOWN` without a clear state, or missing evidence fails the run.

## Refs

- Hide redesign: [#11024](https://github.com/SimonBarnett/bobiverse/issues/11024)
- .NET skeleton SCM name: [#11049](https://github.com/SimonBarnett/bobiverse/issues/11049)
- Digest: [#11047](https://github.com/SimonBarnett/bobiverse/issues/11047)