# Feature request: ircBob starts two Cursor cloud shop clients

Target repo: `SimonBarnett/bobiverse`. Feature request. No new repo.

## Objective

LOCKED: When the ircBob service starts, it joins exactly two dummy clients to its shop. Each client is one Cursor cloud agent, both on the cursor model resolved at start from `/models`. When a seat connects, the ear sends `HELO` with that seat's model, nick, and build. When Jeeves assigns a job to that nick, the ear routes the assign to that cloud agent and replies `ACK` in the current shop syntax. `!BORED`, `NACK`, and `DONE` still follow that agent's completion.

## Success

| id | metric | target | how measured | fail-when |
|----|--------|--------|--------------|-----------|
| S1 | Ear-owned shop clients at start | Exactly 2 dummy nicks in the shop after ircBob is running, and ear start does not launch bob-worker | `bob/docs/mocks/ear-cursor-cloud-pair/home.html` plus ear log lines `step=connect nick=<machine>-cloud1` and `nick=<machine>-cloud2`; process list has no `bob-worker.exe` whose parent is ircBob | 0, 1, or 3+ ear clients, or a tray worker process whose parent is ircBob |
| S2 | Same cursor model | Both agents record one model id taken from `/models` at that start | Ear log `step=resolve model=<id>` once, and both HELO lines carry that same id | Hard-coded slug, the two ids differ, or `/models` fails and a client still starts |
| S3 | HELO on connect | Each seat, once, when it connects: HELO carrying model, nick, and build, sent by the ear as that nick | Shop line at connect includes `model=`, `nick=`, and `build=`, matches S2, and the nick is the one that joined | HELO missing any field; sent before connect; or sent by the cloud agent instead of the ear |
| S4 | Assign path | Jeeves assign addressed to a dummy nick is handed to that nick's cloud agent, then the ear sends ACK in today's syntax | Ear log `step=route` then `step=ack` with `owner/repo#N`; ACK line is `ACK <TYPE> <owner/repo>#<N>` with no nick prefix | ACK before the route, ACK from the cloud agent text, or ACK grammar that is not the current line |
| S5 | Completion lines | !BORED when idle, NACK on decline, DONE when the cloud agent finishes, each as that nick | IRC line matches that agent's completion; verb is `NACK` | Line before the matching completion, verb `NAK`, or a local TUI seat emits it for that client |
| S6 | Job types | ACK only FR, MRB, and FIX | Assign of those three types is routed and ACKed; any other type, including UAT, gets NACK and is not routed | An ACK for a type outside those three, or a cloud-agent run started for a NACKd assign |
| S7 | Debug log | One ear log line for each of: model resolve, client connect, HELO, assign, route, ACK, NACK, DONE, !BORED, and cloud-agent failure | A line under `bob\logs` contains nick, `step=`, model id on resolve and HELO, and `owner/repo#N` when the step is a job | A shop line with no log line, or a log line that contains a token, password, or key |

## Shape

Primary: service

The product is the ircBob ear process. Tray Agents is unchanged and is not started by the service. The HTML files are state boards of the ear log so the vision gate can see key, empty, and error. They are not a product UI.

LOCKED

## Stack

Default: the existing Windows ircBob service in bobiverse, plus two concurrent Cursor cloud agents. Model id is read from `/models` at process start.

Why: the ear already owns shop presence and the outbox. The work runs on Cursor cloud agents.

Why-not: a local bob-worker.exe seat (tray only, outside this change); a Grok or OpenCode seat (the model source is `/models` on Cursor); a new GitHub repo.

LOCKED

## Architecture

Who talks to what. Phase 0.

```
ircBob start
  -> read current cursor model from /models
  -> open shop client <machine>-cloud1 and <machine>-cloud2
  -> attach one Cursor cloud agent to each nick
seat connects
  -> ear sends HELO with model, nick, and build as that nick
Jeeves assign to that nick
  -> if TYPE is FR, MRB, or FIX: ear routes the assign to that cloud agent
  -> ear sends ACK <TYPE> <owner/repo>#<N>
  -> any other TYPE: ear sends NACK and does not route
agent completion (idle | decline | finish)
  -> ear writes !BORED | NACK | DONE as that nick
```

Trust boundary: the ear uses the Cursor credential the box already has. This pack does not add a secret, a host name, or a SaaS URL.

ACK, NACK, and DONE keep today's shop grammar from `bobiverse-bob-job-irc`. HELO is new and is sent by the ear when the seat connects. The cloud agent does not speak those verbs.

Nicks: `<machine>-cloud1` and `<machine>-cloud2`. `<machine>` is the lowercase shop id. The suffix stays fixed across ear restart. These nicks are not `Bob-<machine>` and not `<machine>-<pid>`.

Debug log, in the existing bob logs: one line per S7 step. Each line has the nick and `step=`. Job steps include `owner/repo#N`. Resolve and HELO include `model=`. Lines never include a credential.

LOCKED

## Screens

No product UI. State boards of the ear log, required by `tools/validate-vision-pack.py`:

| id | file | state |
|----|------|-------|
| M1 | bob/docs/mocks/ear-cursor-cloud-pair/home.html | both cloud seats connected |
| M2 | bob/docs/mocks/ear-cursor-cloud-pair/empty.html | ear up, neither seat connected |
| M3 | bob/docs/mocks/ear-cursor-cloud-pair/error.html | /models failed, no seat started |

## UNKNOWN

- Field order and separators on the HELO line. The three fields model, nick, and build are required. The exact tokens are not locked.
- What build is: product VERSION, cloud-agent id, or git SHA.
- How `/models` is invoked: Cursor CLI command versus a file the ear already reads.
- Whether a cloud-agent failure recycles that one client or restarts both.

## Gap

Today `bob-worker.exe` posts `!bored`, and the seat model writes ACK, DONE, and NACK. ircBob start does not open two shop clients and does not call Cursor cloud agents. This request adds that pair on the ear and leaves tray workers as a manual start.
