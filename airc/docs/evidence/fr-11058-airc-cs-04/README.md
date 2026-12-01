# FR #11058 / AIRC-CS-04 evidence

## Acceptance

- Authenticated (+o/+h) allowlisted `Write-Output ping` receives `out id=... ping` then `DONE id=... exit=0`; unknown shell lines get `code=usage shell Write-Output ping` / exit=2.
- Authenticated `VERSION` receives `out id=... VERSION machine=...` then `DONE exit=0`; unknown JOB verbs get usage refusal.
- Authenticated `UPDATE airc` receives `UPDATE accepted` stub then `DONE exit=0`; malformed UPDATE gets usage refusal.
- Unauthenticated requests on any verb receive `DONE exit=126 not-op` (same irc_ops gate as #11054).
- SCM stays RUNNING (replies only; no detached updater or shell child on the .NET host).

## Verification

```text
dotnet test airc/dotnet/AircServiceNet/AircServiceNet.Tests/AircServiceNet.Tests.csproj -c Release --filter IrcSessionShellJobsUpdate
python -m pytest -q airc/tests/test_fr11058_airc_cs04_service_net_shell_jobs_update.py
```