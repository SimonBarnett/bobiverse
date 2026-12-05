# Vision: Jeeves .NET MEF rewrite

Depends-on: (none)

## Objective

The Jeeves chair is a net8 Windows service with no NSSM. It owns IRC, lazy-loads every catalog command from `commands/`, implements every current chair feature, and files intake on command failure, service error, and service stop.

LOCKED

## Success

| id | metric | target | how measured | fail-when |
|----|--------|--------|--------------|-----------|
| S1 | Runtime command load | Host has no compile-time reference to command projects. Each command project lives under `jeeves/service/commands/<name>`. A DLL in the service `commands` output directory runs after start. | `pytest` `tests/test_jeeves_mef_catalog.py` builds the host and one fixture part separately and invokes the fixture command. | A command project sits outside `commands/`, or the host project references it. |
| S2 | Help from the part | `!help` lists loaded commands. `!help <command>` prints that part's description and syntax. | `pytest` `tests/test_jeeves_mef_help.py` asserts both exported strings in the help reply. | Help text is hardcoded in the host, or syntax is missing. |
| S3 | One build YAML per command | Each command project has its own build YAML and a CI job that builds only that project. | GitHub Actions workflow jobs name `jeeves/service/commands/<name>`. | One shared YAML is the only command build. |
| S4 | Failed command report | A thrown command POSTs Bob intake, writes one log line, and PRIVMSGs an announce. | `pytest` `tests/test_jeeves_mef_command_failure.py` asserts intake, log, and announce once each. | Any of the three calls is skipped. |
| S4b | Service stop and service errors | Service stop and an unhandled service error each write one log line and POST one intake issue. Announce when IRC is still up. Stop still files intake if announce cannot be sent. | `pytest` `tests/test_jeeves_mef_service_failure.py` covers the stop path and a host throw. | Stop or a service error skips intake or the log line. |
| S5 | Service without NSSM | The chair runs as a Windows service. NSSM is absent from the install script. | `pytest` `tests/test_jeeves_mef_service_install.py` reads the install script for `UseWindowsService` and fails if it contains `nssm`. | Install still calls NSSM. |
| S6 | Catalog parity | Every verb on `https://bob.ntsa.uk/jeeves/commands/` and in `common/scripts/chair_commands.py` has `jeeves/service/commands/<name>`. Includes `status` and `stuck`. Same who-may-run rule, reply, and state change. | `pytest` `tests/test_jeeves_mef_catalog_names.py` diffs `COMMANDS` against `commands/` folder names. | Any catalog name has no project, or a reply is canned with no state change. |
| S7 | Full feature replacement | IRC, auth, queue and offer, focus, GitHub resync, webhooks, roster and ChanServ, ignore, sweep, assign, recycle, register, and shop wire run in this service. | `pytest` modules under `tests/jeeves_mef/` assert fixture behavior per engine. The install child removes the old chair from the service path. | A current feature is stubbed or still served by the old process. |

## Shape

Primary: service

Hybrid note: IRC and the command parts are delivery inside the service. There is no product UI.

LOCKED

## Stack

Default: net8 Windows Service via `Microsoft.Extensions.Hosting` and `UseWindowsService`. MEF loads DLLs from the deployed `commands` directory. One build YAML per command project.

Why: the chair must be a real Windows service, and each `!command` must load without a host rebuild.

Why-not: NSSM is forbidden. A single project that switches on command name cannot lazy-load parts.

LOCKED

## Architecture

The host process owns IRC and the engines. Command parts call the host API. They do not open sockets.

Host loads a command part and the part calls the host API.

```mermaid
flowchart LR
  irc[Irc] --> host[JeevesHost]
  host --> catalog[MefCatalog]
  catalog --> part[CommandPart]
  part --> api[HostApi]
  api --> host
```

A command throw and a service fault both reach intake and the log.

```mermaid
flowchart LR
  part[CommandPart] -->|throws| host[JeevesHost]
  host --> intake[BobIntake]
  host --> log[Log]
  host --> announce[IrcAnnounce]
```

- **JeevesHost:** net8 worker. IRC session, reconnect, and the engines: queue, offer, focus, auth, resync, webhooks, roster. No command-name switch.
- **Layout:** `jeeves/service/commands/<name>` is one project per verb. Runtime DLLs sit in the service `commands` directory.
- **Catalog:** lazy load on first use. Each part exports name, description, syntax, and execute. `!help` reads exports and does not call execute.
- **Inventory:** `https://bob.ntsa.uk/jeeves/commands/` and `chair_commands.py` `COMMANDS`. Closed set: help, list, filter, status, stuck, focus, unfocus, ignore, unignore, ignored, assign, resync, sweep, recycle, build, installtest, register, unregister, pin, unpin, cleargiveup, startworker, ping, and shop wire bored plus ACK, DONE, NACK, GIVEUP. `!filter` is its own part and keeps the list alias. `!startworker` keeps ear-side behavior inside its part.
- **Failures:** command failure does intake, log, and announce. Service stop and unhandled errors do log and intake, and announce when IRC is up.
- **Install:** Windows Service. No NSSM. Install work is a separate child from portable code.

LOCKED

## Screens

No product UI. Stubs satisfy the mocks gate.

| id | file | state |
|----|------|-------|
| M1 | docs/mocks/jeeves-net-mef/home.html | no product UI |
| M2 | docs/mocks/jeeves-net-mef/empty.html | empty |
| M3 | docs/mocks/jeeves-net-mef/error.html | error |

## Digest chart

Parent digest is not a job. After it is unheld, the host is the only shared predecessor. Engines run in parallel. Each command waits on the host and the one engine it calls.

## LOCKED

- Shape service, stack net8, full catalog parity, full feature replacement, intake on stop and errors.

## UNKNOWN

- Which MEF package (`System.Composition` or classic MEF) wins the host spike. The host FR picks the one that loads a DLL with no compile-time reference.
