# gitjobs MSSQL connection (walrus)

Persistence for the Jeeves SQL gitjobs theme (digest #10992). Writers upsert job
rows that mirror `queue.json` buckets (`unaccepted`, `accepted`, `done`). When
`BOB_GITJOBS_QUEUE_SOT=sql` and gitjobs is configured, bored/assign and
`GET /bob/v1/report` read a **JSON projection** from SQL (FR #10995), not
`queue.json` as source of truth. The frozen `offer_preplan` path still must not
load a SQL driver (FR-1 out of scope).

## Where it lives

| Piece | Location |
|-------|----------|
| Schema DDL | `jeeves/sql/gitjobs/001_schema.sql` |
| Migrate validate (CI) | `python common/scripts/gitjobs_migrate.py --dry-run` |
| Live apply | Walrus MSSQL via `sqlcmd` or `Invoke-Sqlcmd` against `001_schema.sql` |

On walrus the database name is **`git`** (`gitjobs` is the **schema** inside that
database). Operators create the empty `git` database once; `001_schema.sql` is
idempotent on objects.

## Walrus instance `WALRUS\BOB` (FR #11035)

Seats and fleet services reach gitjobs with **Windows integrated security** only.
There is no SQL login and no password in configuration.

| Item | Value |
|------|-------|
| Host | `walrus` (`walrus.wonderland.local`) |
| Instance | `BOB` (`WALRUS\BOB`) |
| Database | `git` |
| TCP port | `14333` (static; firewall allows every profile) |
| SQL Browser | UDP `1434` — `walrus\BOB` resolves via browser when not using the port |
| Encrypt | Trust server certificate (`TrustServerCertificate=true`) |

ADO / sqlcmd (instance name):

```text
Server=walrus\BOB;Database=git;Integrated Security=true;TrustServerCertificate=true
```

Direct port when browser lookup fails:

```text
Server=walrus,14333;Database=git;Integrated Security=true;TrustServerCertificate=true
```

Equivalent env for tools (`gitjobs_conn.mssql_connection_string`):

```text
BOB_GITJOBS_SERVER=walrus\BOB
BOB_GITJOBS_DATABASE=git
```

Or `BOB_GITJOBS_SERVER=walrus,14333` when the instance listener is pinned by port.

### Who can connect (machine accounts)

The seat or service process must run as a Windows principal that is `sysadmin` on
`WALRUS\BOB` (typically a **machine account**, not an interactive user login).

| Principal | Where |
|-----------|-------|
| `NT AUTHORITY\SYSTEM` | LocalSystem on walrus |
| `WONDERLAND\WALRUS$` | walrus machine account |
| `WONDERLAND\MARCHHARE$` | marchhare machine account |
| `WONDERLAND\FLAMINGO$` | flamingo machine account |

`WONDERLAND\Administrator` is not a SQL login on the instance (expected). Other
fleet boxes need their computer account created in AD and granted access before
seats on those machines can write SQL.

## Fleet-readable connection (no secrets in repo)

Seats and tools discover settings from **environment variables** only. Credential
material stays in operator DPAPI / secret stores on walrus, never in git.

| Variable | Purpose |
|----------|---------|
| `BOB_GITJOBS_SERVER` | SQL Server `walrus\BOB` or `walrus,14333` |
| `BOB_GITJOBS_DATABASE` | Database name (default `git`) |
| `BOB_GITJOBS_CONNECTION_STRING` | Optional full ADO/sqlcmd string when server+db is not enough |
| `BOB_GITJOBS_TRUST_SERVER_CERTIFICATE` | Default `yes` — sets ODBC `TrustServerCertificate` (FR #11035) |
| `BOB_GITJOBS_SQLITE_PATH` | CI/local sqlite file (same `Job` shape as MSSQL; not for walrus prod) |
| `BOB_GITJOBS_QUEUE_SOT` | `sql` (default when gitjobs configured) projects JSON from SQL; `file` keeps legacy `queue.json` reads |

**Publisher:** `common/scripts/gitjobs_project.py` (FR #10995) builds the
queue-shaped JSON document from SQL and writes `queue.projected.json`.

**Writers:** BobCallback / hourly resync writers (FR-2+) use the connection string
with permissions to `INSERT`/`UPDATE`/`DELETE` on `gitjobs.Job`.

**Not SQL writers on offer path:** worker seats, monitor checks; frozen
`offer_preplan` stays **json-only** (no `pyodbc` / `SqlClient`; chair Python may
project when env is set).

## HTTP `/gitlocal`

BobCallback serves `/gitlocal`. Callers must be on the report allow-list
(`BOB_REPORT_ALLOW`, default `127.0.0.1` and `::1`). There is no shared
password. GitHub deliveries stay on `POST /bob/v1/git`. BobCallback writes
`gitjobs.Repo` and `gitjobs.Job` from that body. `repository` creates or
renames a repo. `issues` and `pull_request` upsert the job. Closed moves it
to bucket `done`.

| Verb | Path | Effect |
|------|------|--------|
| GET | `/gitlocal` | List jobs. Query `bucket`, `repo`, `task`, `issue_id`. |
| GET | `/gitlocal/work` | Sorted hand-out list. Focus priority, then MRB, UAT, FR, FIX, then issue number. Rows whose `depends_on` target is still unaccepted or accepted are left out. A row is also omitted when an open Depends-on predecessor carries label `hold` or `on-hold` (an unheld open predecessor stays; a closed predecessor does not gate). When the predecessor is missing from SQL, BobCallback reads the public GitHub issue (cached ~120s); a failed read omits the child (fail-closed). `include_blocked=1` keeps dependency-blocked rows and sets `blocked`; held-predecessor rows stay omitted. |
| PUT, POST | `/gitlocal` | Upsert one job. Body needs `bucket`, `repo`, `task`, `issue_id`. |
| PATCH | `/gitlocal` | Shallow job update, or a GitHub payload (`repository` plus `issue` or `pull_request`) that changes title, url, and state only. |
| DELETE | `/gitlocal` | Delete that job identity. |
| GET | `/gitlocal/notes` | List notes. Query `repo`, `job_id`, `note_id`. |
| POST | `/gitlocal/notes` | Add a note. Body needs `repo`, `author`, `body`. `job_id` is optional. |
| PATCH | `/gitlocal/notes` | Change `body` for `note_id`. |
| DELETE | `/gitlocal/notes` | Delete `note_id`. |

`bucket` is `unaccepted`, `accepted`, or `done`. `depends_on` is a list of `#N` (same repo) or `owner/repo#N` tokens, stored on the row and in `gitjobs.JobDepend`. `focus_priority` is an integer (lower is sooner), the same number as a focus-list priority. Example:

```text
PUT /gitlocal
{"bucket":"unaccepted","repo":"SimonBarnett/bobiverse","task":"FR","issue_id":"#10993","title":"schema"}
```

Integrated Windows auth from walrus or a fleet jump host is the default. SQL login
names and passwords are never documented here.

## CAST IRON: no machine pin

Theme FRs (#10993 and children) are **implement anywhere**. Do not add
`require_machine: walrus`, `needs-walrus`, or operator pins to these issues. Schema
work lands in-repo; walrus apply is a normal post-merge ops step, not a seat
GIVEUP gate.

## Verify after apply

```text
SELECT Version, AppliedAtUtc FROM gitjobs.SchemaVersion;
SELECT Bucket, COUNT(*) FROM gitjobs.Job GROUP BY Bucket;
```

## Related

- Vision: `jeeves/docs/feature-request-jeeves-sql-gitjobs-preplan-2026-11-30.md`
- FR index: `jeeves/docs/fr-index-jeeves-sql-gitjobs-preplan-2026-11-30.md`