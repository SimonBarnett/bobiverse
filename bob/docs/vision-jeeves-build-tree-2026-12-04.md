# Vision: Jeeves !build numbered tree

Feature request on `SimonBarnett/bobiverse`. Gap base: `origin/main` `49018f3f8`.
No new repo. Shape stays the chair service.

## Objective

An operator can `!build` one catalog code, Jeeves builds unpublished dependency workflows first, GitHub webhooks update gitjobs only, and the chair learns progress by GET `/gitlocal`.

LOCKED

## Success

| id | metric | target | how measured | fail-when |
|----|--------|--------|--------------|-----------|
| S1 | Catalog code | Every seeded build row has a code `N`, `N.M`, or `N.M.K`. A workflow dependency is a child row, not only free text. | `pytest` on the catalog loader asserts codes `1`, `1.1`, `1.1.1`, and `1.1.2` and that `1.1` children are the `.K` rows. | A dependency exists only as free text in `DepJson` with no child code. |
| S2 | Leaf stays alone | `!build 1.1.2` routes a dispatch for that node only. | `pytest` in `jeeves/tests/test_fr4186_numeric_build_version.py` style: the route contains the leaf workflow and does not contain the parent or a sibling. | The route includes a sibling or parent workflow. |
| S3 | CI watch via GET | A `workflow_run` webhook is stored by `/gitlocal` and is not delivered to the chair. While a build is open the chair GETs `/gitlocal` at least every 60 seconds. Bare `!build` lists codes from that body. | `pytest` asserts the progress client method is GET, the timer interval is at most 60 seconds, a fixture GET body changes the in-progress reply, and the chair module source does not import `gitjobs_store`. | The chair imports `gitjobs_store`, opens SQL, or accepts a progress POST. |
| S4 | FIX loop | A GET body with `conclusion=failure` files one FIX whose body contains `FailLog`. A later GET that shows that FIX closed enqueues the same workflow once. | `pytest` with two fixture GET bodies and no live GitHub call. The second test asserts one dispatch. | Failure only announces, or close does not re-dispatch. |
| S5 | Pass announce | A GET body with `conclusion=success` sends one `#bobiverse` line containing the catalog code. | `pytest` on the chair announce helper given a fixture GET body. The line contains the code. | Success is silent or the line has no catalog code. |
| S6 | Unpublished dependencies first | Building `1.1` when `1.1.2` HEAD is ahead of `main` and `1.1.1` is not, dispatches `1.1.2` and holds `1.1` until a GET `/gitlocal` body reports that dependency as success. | `pytest` with a fake `main..HEAD` count and a fixture GET body. No live git and no SQL. | An up-to-date dependency is built, the parent starts early, or the hold is released by a SQL read or a POST into the chair. |

LOCKED

## Shape

Primary: **service**

The product is the ircJeeves `!build` command. IRC replies are the surface. There is no website and no app UI.

LOCKED

## Stack

Default: chair Python in `jeeves/` and `common/scripts`, with `gitjobs.Build` and `gitjobs.Ci` reached only through `/gitlocal` in `common/scripts/gitjobs_http.py`. GitHub `workflow_dispatch` starts CI. `workflow_run` webhooks already aimed at `https://bob.ntsa.uk/bob/v1/git` stop at `/gitlocal`.

Why: the catalog, the Ci table, and `/gitlocal` already exist.

Why-not: a new database, a chair SQL connection, or a webhook POST into Jeeves.

LOCKED

## Architecture

The chair asks GitHub if a dependency HEAD is ahead of `main`. It dispatches workflows. It never opens SQL. `/gitlocal` is the only reader and writer of `gitjobs`.

Caption: selected node, unpublished dependency, and the GET the chair uses for progress.

```mermaid
flowchart TD
  cmd["build command"] --> row[Build row]
  row --> ahead{"child ahead of main"}
  ahead -->|yes| dep[dispatch dependency]
  ahead -->|no| self[dispatch selected]
  dep --> hook[workflow_run webhook]
  hook --> gitlocal[gitlocal writes Ci]
  gitlocal --> get[Jeeves GET gitlocal]
  get -->|success| self
  self --> reply[in-progress reply]
```

Caption: CI states the chair sees on successive GET bodies.

```mermaid
stateDiagram-v2
  [*] --> InProgress
  InProgress --> Passed
  InProgress --> FixOpen: conclusion failure
  FixOpen --> InProgress: FIX issue closed
  Passed --> [*]
```

LOCKED

## Screens

No product UI. Stubs for the service shape live in `bob/docs/mocks/jeeves-build-tree/`. They show the IRC replies for in progress, nothing building, and CI failure. No PNGs.

## Already on origin/main

- `!build <n> [x.y.z]` selects a flat catalog row in `common/scripts/builds_catalog.py` and `decide_build` in `common/scripts/bobiverse_build.py`. A trailing `x.y.z` or `x.y.z.w` is the WiX ProductVersion.
- `gitjobs.Build` has `DepJson`. `gitjobs.Ci` stores `workflow_run` rows (`Source`, `Status`, `Conclusion`, `WorkflowPath`, `BuildId`, `FailLog`) in `common/scripts/gitjobs_store.py`.
- `workflow_run` is allowlisted and written into that Ci table.
- `/gitlocal` in `common/scripts/gitjobs_http.py` is the local database API. It does not yet serve a build-progress document for this tree, and the chair does not GET it on a timer.

## Locked behaviour

- `1` is a repo, `1.1` is a workflow, `1.1.1` is a dependency of that workflow. Example: Jeeves MSI is `1.1`, Jeeves is `1.1.1`, Webhooks is `1.1.2`.
- `!build 1.1.2` builds Webhooks only.
- `!build 1.1 0.1.40` is catalog `1.1` at WiX version `0.1.40`. A token with three or four numeric parts is a version. `1`, `1.1`, and `1.1.2` are catalog codes.
- Unpublished means `main..HEAD` commit count is greater than 0 on that child's catalog ref. Those children dispatch first, in code order. Children that are not ahead are skipped.
- The parent waits until GET `/gitlocal` shows `conclusion=success` for every unpublished dependency. A dependency failure does not start the parent.
- While a build is open, GET `/gitlocal` at least once every 60 seconds. Bare `!build` also GETs.
- CI failure opens one FIX issue on the node repo. The body contains the workflow name, code, head SHA, HTML URL, and `FailLog`. The same code and SHA comments the open FIX instead of opening a second issue.
- FIX complete means that issue is closed. The next GET that shows it closed re-dispatches that workflow once. The parent stays held until a GET shows the re-run passed.
- Pass: one PRIVMSG to `#bobiverse` with the code, workflow name, and run URL.
