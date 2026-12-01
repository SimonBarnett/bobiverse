---
name: bobiverse-gitjobs
description: >
  WALRUS\BOB database git, schema gitjobs. Repo is the parent of Job.
  Focus is columns on gitjobs.Repo, not a job row. Hourly GitHub resync
  writes SQL only when BOB_GITJOBS_SERVER is set and pyodbc can open the
  installed ODBC driver.
github: https://github.com/SimonBarnett/bobiverse
---

# gitjobs database

Windows integrated security. No SQL password. Connection is `BOB_GITJOBS_SERVER` plus database `git`. Those two are appliance settings in the Gitjobs database group on `https://bob.ntsa.uk/jeeves`. Empty server keeps the JSON files. A change needs an ircJeeves restart before the process reads it. The helper picks the first installed driver among ODBC 18, ODBC 17, and SQL Server.

## Tables

- `gitjobs.Repo` is one row per `owner/name`. `RepoId` is the primary key. `Name` is unique.
- `gitjobs.Job.RepoId` references `gitjobs.Repo`. The queue text column `Job.Repo` stays for the JSON mirror.
- Focus is on the repo: `InFocus`, `FocusPriority` (lower is sooner), `FocusLabel`, `FocusStrict`. A repo with `InFocus=0` is known but not in the chair focus set.
- `gitjobs.RepoFlag` is `(RepoId, Flag)`. The GitHub topic `priority-customer` is stored as flag `priority-customer`. That flag adds low focus (`FocusPriority` 9, label `low`) only when the repo has no stronger focus. High (1) and medium (5) stay.
- Jobs stay in buckets `unaccepted`, `accepted`, `done`. Do not store focus as a job.
- `gitjobs.Note` is an agent comment. `RepoId` is required. `JobId` is optional. `Author` is the seat nick. `Body` is the comment. Notes are append-only.
- `gitjobs.JiraTicket` stores `/bob/v1/jira` tickets when `BOB_GITJOBS_SERVER` is set. `TicketKey` is the Jira issue key. `PayloadJson` is the normalized record. `CustomerId` is set when `project` matches `gitjobs.Customer.Name`. These rows are not GitHub jobs, so they do not use `RepoId`.
- `gitjobs.AgentModel` stores the seat weights (agent, cli, model, context, effort). `gitjobs.CliModel` stores each CLI model list. `GET /bob/v1/models` reads those tables when `BOB_GITJOBS_SERVER` is set. These rows are not repo builds, so they do not use `RepoId`.
- `gitjobs.Build` stores the `!build` catalog. `RepoId` references `gitjobs.Repo` from the `yml` owner/name. `GET /bob/v1/builds` reads that table when `BOB_GITJOBS_SERVER` is set.
- `gitjobs.Hours` stores `/bob/v1/hours` entries when `BOB_GITJOBS_SERVER` is set. `Username` is required on POST. `CustomerId` references the customer. `TaskCustomerId`, `TaskKind`, and `TaskPath` reference `CustomerTask` when `wbs` or `task_path` matches that task.
- `gitjobs.Customer`, `CustomerTask`, and `CustomerRepo` hold the priority customer catalog. `CustomerRepo.RepoId` references `gitjobs.Repo`. A `priority-customer` repo links to the customer whose name is the repo short name. `GET/POST /bob/v1/gitcust` reads and writes those tables when `BOB_GITJOBS_SERVER` is set.
- The database API is `/gitlocal` (GET/PUT/PATCH/POST/DELETE), plus `/gitlocal/work` and `/gitlocal/notes`.
- GitHub repo webhooks stay on `POST /bob/v1/git`. Do not add another public path. BobCallback writes `gitjobs.Repo` and `gitjobs.Job` from that delivery. `repository` creates or renames a repo. `issues` upserts an FR. `pull_request` upserts an MRB. Closed moves the job to `done`. A closed database does not change the 204.
- Each accepted delivery logs one line: `INFO git webhook event=… action=… repo=… number=… state=… db=ok|unconfigured bucket=…`. No body and no signature.
- The webhooks site kit and the Jeeves chair are different builds. Site kit: `.github/workflows/build-jeeves-webhooks.yml` and `.bobiverse/build-webhooks.yml` (`Pack-BobWebhooksSiteKit.ps1`, artifact `jeeves-webhooks`). Chair: `.github/workflows/build-jeeves.yml`. The site kit does not contain the `POST /bob/v1/git` Python handler. Do not install a red `build-jeeves` artifact to ship that handler.

## Hourly refresh

The chair hourly path is `chair_health.resync_cycle` then `gitclaim._write_queue` then `gitjobs_store.after_queue_write` (queue upsert, `Job.RepoId` link, then `focus.json` onto `gitjobs.Repo`). SQL errors there are swallowed so the queue file still saves.

On MSSQL, `Job.FocusPriority` is cleared and not written from queue rows; focus lives on `gitjobs.Repo` only (FR #11324).

The live ircJeeves service does not set `BOB_GITJOBS_SERVER`. Its hourly log line `github-resync ok` updates `queue.json` only. A manual populate from a checkout must set the server env, have `pyodbc`, and call `sync_queue_document` on that queue. Confirm with `SELECT Bucket, COUNT(*) FROM gitjobs.Job GROUP BY Bucket` and `SELECT Name, FocusPriority FROM gitjobs.Repo WHERE InFocus=1`.

## Load

1. Apply `jeeves/sql/gitjobs/*.sql` in order through SqlClient. `sqlcmd` can exit 0 without creating objects.
2. Run a queue sync (`sync_queue_document` / hourly resync) so jobs upsert, `Job.RepoId` links, and `focus.json` mirrors onto `gitjobs.Repo` automatically when `BOB_DIGEST_HOME` is set.
