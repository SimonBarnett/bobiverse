# FR #11057 / AIRC-CS-08 evidence (flamingo)

## Acceptance (digest #11047)

| id | check |
|---|---|
| S1 | `Airc` RUNNING within 30s after final register; one `airc-service-net.exe` PID; no Event 7039 |
| S2 | `Invoke-AircServiceControl.ps1 status` reports RUNNING; shop `STATUS` PRIVMSG succeeds (CS-03) |
| S3 | Before cutover script runs `stop-interim-airc`, interim nssm `Airc` was RUNNING |
| S4 | Host uses `airc-service-net.exe` (not PyInstaller tree) |
| S5 | FR #11290: after cutover, `sc sdshow Airc` matches locked hide SDDL (IU deny; same as Install-Airc) |

## Operator steps (flamingo)

Prerequisites: CS-03 (#11054), CS-06 (#11051), CS-07 (#11052), and #11024 merged; `airc-service-net.exe` laid under `C:\ai\airc\`.

```powershell
# Elevation required.
powershell -NoProfile -File C:\ai\airc\scripts\Invoke-AircServiceNetFlamingoCutover.ps1 -WhatIf
powershell -NoProfile -File C:\ai\airc\scripts\Invoke-AircServiceNetFlamingoCutover.ps1
sc.exe qc Airc
powershell -NoProfile -File C:\ai\airc\scripts\Invoke-AircServiceControl.ps1 status
sc.exe sdshow Airc
```

## CI

```text
python -m pytest -q airc/tests/test_fr11057_airc_cs08_flamingo_cutover.py
powershell -NoProfile -File airc/scripts/Invoke-AircServiceNetFlamingoCutover.ps1 -SelfTest
```

## What we could not test live

Full flamingo IRC `STATUS` PRIVMSG and hide SDDL lab checks require the fleet box and merged CS-06 helper; this PR pins cutover ordering and scripts only.