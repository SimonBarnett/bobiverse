# FR #11054 / AIRC-CS-03 evidence

## Acceptance

- Unauthenticated `PRIVMSG` `STATUS` on the shop channel receives `DONE exit=126 not-op`.
- Authenticated (+o/+h from NAMES/MODE) `STATUS` receives `out id=... seq=1 STATUS machine=...` then `DONE id=... exit=0`.
- Service host stays on SCM RUNNING path (no stop on STATUS handling).

## Verification

```text
dotnet test airc/dotnet/AircServiceNet/AircServiceNet.Tests/AircServiceNet.Tests.csproj -c Release --filter IrcSessionStatus
python -m pytest -q airc/tests/test_fr11054_airc_cs03_service_net_status.py
```