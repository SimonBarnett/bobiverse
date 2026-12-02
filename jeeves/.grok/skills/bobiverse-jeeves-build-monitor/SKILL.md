---
name: bobiverse-jeeves-build-monitor
description: >
  Watch a Jeeves CI build from gitjobs.Ci and install only a green
  build-jeeves whose commit contains the change. On failure, one covering
  PR, merge, then build again. Use when build-jeeves is queued, GitHub
  Actions is rate-limited, or /bobiverse-jeeves-build-monitor.
depends_on:
  - bobiverse-jeeves-agent-build
  - bobiverse-jeeves-agent-install
---

# bobiverse-jeeves-build-monitor

Progress for `build-jeeves` is the `gitjobs.Ci` row, not `gh run list`.
`github_db_webhook` writes `workflow_run` and `check_run` from `POST /bob/v1/git`.

## Read the row

Database `git` on `WALRUS\BOB`, schema `gitjobs`, Windows integrated auth.
The legacy ODBC driver named `SQL Server` rejects `Encrypt=yes`. Connect with
`DRIVER={SQL Server};SERVER=WALRUS\BOB;DATABASE=git;Trusted_Connection=yes;`.

```sql
SELECT TOP 8 c.UpdatedAtUtc, c.Status, c.Conclusion, c.HeadSha, c.ExternalId, c.HtmlUrl
FROM gitjobs.Ci c
JOIN gitjobs.Repo r ON r.RepoId = c.RepoId
WHERE r.Name = 'SimonBarnett/bobiverse'
  AND c.Source = 'workflow_run'
  AND c.Name = 'build-jeeves'
ORDER BY c.UpdatedAtUtc DESC
```

`ExternalId` is the GitHub Actions run id. `Status` is `queued` or `in_progress` until `completed`. `Conclusion` is empty until then. A missing row means that commit has not been recorded yet. Keep polling. Do not treat another commit's green or red row as this build.

## Install only the wanted commit

Install when a `workflow_run` named `build-jeeves` is `completed` / `success` and `git merge-base --is-ancestor <wanted-sha> <HeadSha>` exits 0. Then follow `bobiverse-jeeves-agent-install` (`Install-JeevesWalrusWinRm.ps1 -SiYes` only after Si's yes for that build). A green run on a different commit is not the artifact.

## When that run fails

One covering pull request for the failure that belongs to the wanted commit. Merge it, then wait for the new `build-jeeves` row. Do not fold an unrelated red `main` suite into that pull request. A red `build-jeeves` on another SHA is evidence for its own issue, not a reason to install or to rewrite this change.

## Stop

- No green `build-jeeves` whose `HeadSha` contains the wanted commit: do not install.
- Hash mismatch or missing manifest on the downloaded artifact: stop, as in `bobiverse-jeeves-agent-build`.
- Never compile `jeeves.exe` locally to skip a red or missing CI run.
