# Vision: Jeeves .NET MEF rewrite

Depends-on: (none)

## Objective

The Jeeves chair is a net8 Windows service with no NSSM. It owns IRC, lazy-loads every catalog command from `commands/`, implements every current chair feature, and files intake on command failure, service error, and service stop.

LOCKED

## Success

| id | metric | target | how measured | fail-when |
|----|--------|--------|--------------|-----------|
| S1 | Runtime command load | Host has no compile-time reference to command projects. Each command project lives under `jeeves/service/commands/<name>`. A DLL in the service `commands` output directory runs after start. | The service CI job runs only `pytest` under `jeeves/service/tests`, including one fixture part. It does not run `jeeves/service/commands/*/tests`. | A command project sits outside `commands/`, the host project references it, or the service CI runs a command test suite. |
| S2 | Help from the part | `!help` lists loaded commands. `!help <command>` prints that part's description and syntax. | The `help` command CI job runs only `pytest` under `jeeves/service/commands/help/tests`. | Help text is hardcoded in the host, syntax is missing, or the help CI runs the service suite. |
| S3 | One build YAML per command | Each command project has its own build YAML. That CI job builds that project and runs only that project's tests. | The CI workflow for `jeeves/service/commands/<name>` invokes only `jeeves/service/commands/<name>/tests`. | One shared YAML builds every command, or a command CI runs another project's tests. |
| S4 | Failed command report | A thrown command POSTs Bob intake, writes one log line, and PRIVMSGs an announce. | The service CI job runs only `pytest` `jeeves/service/tests` for the host failure path, using a fixture part. | Any of the three calls is skipped, or this check lives in a command test suite. |
| S4b | Service stop and service errors | Service stop and an unhandled service error each write one log line and POST one intake issue. Announce when IRC is still up. Stop still files intake if announce cannot be sent. | The service CI job runs only `pytest` `jeeves/service/tests` for stop and host throw. | Stop or a service error skips intake or the log line, or a command CI runs this test. |
| S5 | Service without NSSM | The chair runs as a Windows service. NSSM is absent from the install script. | The install CI job runs only its install-script test and does not run command tests. | Install still calls NSSM, or the install CI runs MEF suites. |
| S6 | Catalog parity | Every surviving command part has `jeeves/service/commands/<name>` and `jeeves/service/commands/<name>/tests`. A folded verb is a form or a report line of that part, not its own folder. `!status` includes the stuck line. Same who-may-run rule, reply, and state change. | The service CI diffs the closed-set part names against folder names. Each command CI runs only that command's tests and asserts reply plus state change. | A closed-set part has no project or no test suite, a folded verb has its own project, a reply is canned, or a command CI runs tests outside its folder. |
| S7 | Full feature replacement | IRC over a websocket on port 443 only, auth, queue and offer, focus, webhook-fed queue state, roster and ChanServ, ignore, grant replan, assign, register, and shop wire run in this service. The chair never fetches issues or pull requests itself. Webhooks are the only ingress. | Each engine project's CI runs only that engine's tests. `pytest` `jeeves/service/engines/resync/tests` fails if that project references an issue-host client or a source-control executable. | A current feature is stubbed, still on the old process, or any chair project fetches issues or pull requests itself. |
| S8 | CI scope | The service build tests only the service. Each MEF build tests only that MEF. | Each workflow job's test command is a single project path: `jeeves/service/tests` or `jeeves/service/commands/<name>/tests`. | A job runs the full tree, a solution-wide `dotnet test`, or another project's tests. |
| S9 | Chair stability | The port keeps the last day's chair fixes. No `+o` self-spam. A reconnect rejoins IRC on the same websocket to port 443. Reader-stale sample 1 logs and stays Running. Sample 2 reconnects in process and JOINs. The host never calls `os._exit` on a stale reader. Idle offer refuses a nick that is not in the shop. `!assign` names no nick, refuses a gate that already fails, and on a later skip clears the mark and PMs the assigner. The mark is not offered before JOIN. `!status` shows `next:` and webhook age. A retired verb replies with its replacement. A service failure files one intake. | `pytest` `jeeves/service/tests` covers sample 1 staying Running, sample 2 JOIN, no `os._exit`, and intake. `pytest` `jeeves/service/engines/roster/tests` covers already-opped MODE and a 353 that omits the nick. `pytest` `jeeves/service/engines/queue/tests` covers absent nicks, assign skip, and the JOIN hold. `pytest` `jeeves/service/commands/assign/tests` covers immediate refusal. `pytest` `jeeves/service/commands/status/tests` covers `next:` and webhook age. `pytest` `jeeves/service/commands/help/tests` covers retired verbs. Evidence issues: #13145, #13311, #13212, #13221, #13244, #13144, #13213, #13148. | The chair MODE +o itself while already opped, stays Running with no JOIN after reconnect, calls `os._exit` on a stale reader, offers a nick that is only on worker_list, leaves a failed assign mark in silence, or swallows a service failure with a log line only. |
| S10 | Existing process rules | The port keeps the live chair rules that are not a single verb: host pin, nick-taken abort, one instance, HTTP callback, and the offer gates in the offer module and `chair_commands.py`. | `pytest` `jeeves/service/tests` covers host pin, nick taken, and bare-argv exit 2. `pytest` `jeeves/service/engines/queue/tests` covers each offer gate below. | The chair starts on the wrong host, takes a suffixed nick, offers through an open Depends-on or a held digest, or drops the HTTP listener. |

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

The host process owns IRC and the engines. Command parts call the host API, including roster and ChanServ. They do not open sockets and they do not talk to ChanServ themselves.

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

- **JeevesHost:** net8 worker. The only IRC connection is a websocket on port 443, subprotocol `text.ircv3.net`. Reconnect uses that same websocket. Plain sockets, port 6667, and port 6697 fail the host test. The local bobcallback listener is not an IRC connection. Engines: queue, offer, focus, auth, resync, webhooks, roster. No command-name switch.
- **Layout:** `jeeves/service/commands/<name>` is one project per verb. Runtime DLLs sit in the service `commands` directory.
- **Catalog:** lazy load on first use. Each part exports name, description, syntax, and execute. `!help` reads exports and does not call execute.
- **Inventory:** `https://bob.ntsa.uk/jeeves/commands/` and `chair_commands.py` `COMMANDS`. Closed set: help, status, focus, ignore, assign, resync, build, register, pin, cleargiveup, ping, and shop wire bored plus ACK, DONE, NACK, GIVEUP. `!focus` is one part: bare `!focus` is the queue list, including `all`, a repo, `fr`, `mrb`, and `uat`. `!focus +` adds and `!focus -` removes. `!ignore` is one part: bare `!ignore` lists, `!ignore +owner/name` adds, `!ignore -owner/name` removes. `!pin` is one part: `!pin +owner/repo#N <machine>` pins, `!pin -owner/repo#N` clears. `!register` is one part: `!register +<#channel|machine>` registers, `!register -<#channel|machine>` unregisters only after `confirm` or a repeat within 60 seconds, and `dry-run` sends nothing. `!resync` is one part: bare `!resync` refreshes the queue and replans grants, and `!resync #channel` replans that channel. `!assign <owner/name> <FR|MRB|UAT|FIX> <number>` marks that job for the next `!bored` and does not name a seat. The mark beats focus order and the priority-customer sort. A gate that already fails is `assign: refused`. A bored seat that cannot take it is `assign: skipped` and the mark clears. `!status` includes `stuck:`, `next:`, and one `webhooks:` age line per repo. Retired verbs reply with the replacement form. `!recycle` and `!startworker` reply that they are Bob ear commands. `!build installtest <owner/name> <version> [tag]` is the install test. Jeeves does not start workers and does not recycle seats. There is no startworker part and no recycle part.
- **Failures:** command failure does intake, log, and announce. Service stop and unhandled errors do log and intake, and announce when IRC is up.
- **Tests:** the service CI runs only `jeeves/service/tests`. Each MEF has `jeeves/service/commands/<name>/tests` and that command's CI runs only that folder. Engine projects test only themselves. No job runs a solution-wide test pass.
- **Stability (last 24h, digest #13211 and #13309):** do not SAMODE +o when the chair is already opped. A NAMES 353 that omits the nick is not lost ops (#13145, #13311). Reader-stale sample 1 only logs and stays Running. Sample 2 reconnects in process and must JOIN again. Never `os._exit` on a stale reader (#13212, #13221, #13244). Idle offer requires live shop membership, not `worker_list` (#13144, #13213). `!assign` names no nick. A gate that already fails is refused. A later skip clears the mark and PMs the assigner. The mark waits for JOIN. `!status` shows that mark and the age of the last stored payload per repo. Retired verbs name the replacement. Every service failure posts one intake (#13148).
- **Existing process (from `jeeves_main.py`, `jeeves_chair_host.py`, `chair_commands.py`, the offer module):** the chair runs only on the configured host (default `walrus`, override `JEEVES_CHAIR_HOST`). A taken primary nick exits. It never uses a suffixed nick. Bare argv with no mode exits 2 and does not take the instance mutex. One mutex. The same process binds the bobcallback HTTP listener (default port 7700) and applies `appliance-settings.json` with environment winning. Offer skips open Depends-on, a held `fr-digest` parent, ignore, give-up, cooldown, needs_human, wrong `require_machine`, self-MRB/UAT, and a seat that is not idle or not in the shop. Focus strict, item-before-repo, `build-jeeves` dispatch-lock, and `priority-customer` sort stay. UAT number 0 is the repo UAT and is queued only when every issue is closed and every PR is merged. Closed and merged facts come from webhook payloads already stored. The chair does not fetch them itself.
- **Install:** Windows Service. No NSSM. The host must not `os._exit` on a stale reader, because that Pause-thrashes a Windows service supervisor. The install child is the only one pinned to the chair host.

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

- Shape service, stack net8, full catalog parity, full feature replacement, intake on stop and errors, and CI scoped to the project that job builds.

## UNKNOWN

- Which MEF package (`System.Composition` or classic MEF) wins the host spike. The host FR picks the one that loads a DLL with no compile-time reference.
