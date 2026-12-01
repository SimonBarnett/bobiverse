# Feature request: Airc console as a native .NET Windows Service

Digest: https://github.com/SimonBarnett/bobiverse/issues/11047 (held fr-digest).
Supersedes #11023 (closed not_planned).

## Gap

Today the console is a PyInstaller airc.exe. `--onefile` cannot be an SCM OWN_PROCESS host (#11021, Event 7039, START_PENDING). Flamingo is back on NSSM until this digest cuts over. The #9131 hide SDDL denies BA/SU, which includes SYSTEM, so the helper cannot status (#11024). Closed #9130 is the Python native host that #11021 broke. Do not Depends-on #9128, #9130, or #9131.

## Objective

A native .NET Windows Service is the Airc console: SCM reaches RUNNING in-process, the fixed hide still lets the helper read status, and the Python/nssm console stays up until cutover.

## Shape

Service. IRC, MSI, and the status helper are delivery. No HTML UI.

## Stack

C# ServiceBase, OWN_PROCESS, one PID. Existing WiX pack. No PyInstaller. No NSSM around the new host.

## Success

| id | metric | target | how measured | fail-when |
|---|---|---|---|---|
| S1 | SCM start | RUNNING within 30s, one PID | sc query; System log has no 7039 for that start | START_PENDING, or bootloader PID != worker PID |
| S2 | STATUS smoke | helper reports Running and shop PRIVMSG STATUS succeeds | helper output plus IRC reply | Access Denied on query, or no STATUS reply |
| S3 | interim console | flamingo Python/nssm Airc stays RUNNING until #11057 merges | sc query before that PR | nssm stopped before the .NET service is RUNNING |
| S4 | artifact | CI publishes a non-PyInstaller .NET service exe | workflow artifact | artifact built with PyInstaller --onefile or --onedir |

## Children

| id | Issue | Depends-on |
|---|---|---|
| CS-01 | #11049 | #11047 |
| CS-02 | #11053 | #11047, #11049 |
| CS-03 | #11054 | #11047, #11053 |
| CS-04 | #11058 | #11047, #11054 |
| CS-05 | #11055 | #11047, #11053 |
| CS-06 | #11051 | #11047, #11049, #11024 |
| CS-07 | #11052 | #11047, #11049 |
| CS-08 | #11057 | #11047, #11054, #11051, #11052, #11024 |

#11057 closes #11021. #11051 and #11057 stay blocked on #11024.

## Non-goals

No Priority, LEGION, or EXTENSION port. No period with zero console on flamingo. No dotnet-under-NSSM as the shipped host.
