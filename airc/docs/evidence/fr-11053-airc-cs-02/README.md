# FR #11053 AIRC-CS-02 evidence

## Unit tests (builder)

```text
dotnet test -c Release airc/dotnet/AircServiceNet/AircServiceNet.Tests/AircServiceNet.Tests.csproj
```

Hermetic fake-transport tests assert handshake order, SASL `AUTHENTICATE +` chunking, and
`joined channel=` only after a server JOIN echo.

## Live SCM (opt-in, elevated host)

Run `airc/scripts/Test-AircServiceNetScm.ps1` with a disposable service, isolated home,
`--shop-mode registered`, and operator-supplied `ergo.password`. Expect `RUNNING` with stable
PID, log lines `registered nick=` and `joined channel=#<machine>`, and no new event 7039.

Live runs are not executed in default CI; record redacted `sc queryex` and log excerpts here
when an operator completes the check.