# FR #11055 AIRC-CS-05 evidence

## Hermetic

- `dotnet test -c Release airc/dotnet/AircServiceNet/AircServiceNet.Tests/AircServiceNet.Tests.csproj`
- `python -m pytest airc/tests/test_fr11055_airc_cs05_wss_agpk.py airc/tests/test_fr11053_airc_cs02_service_net_irc.py -q`

## Live (not run on flamingo-cloud1 seat)

- `sc query` shows `RUNNING` while WSS IRC session is up and log contains `transport=wss` and `agpk-announced`.