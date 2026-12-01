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

Database name is typically **`gitjobs`** on the walrus SQL instance used for fleet
ops. Operators create the empty database once; the script is idempotent on objects.

## Fleet-readable connection (no secrets in repo)

Seats and tools discover settings from **environment variables** only. Credential
material stays in operator DPAPI / secret stores on walrus, never in git.

| Variable | Purpose |
|----------|---------|
| `BOB_GITJOBS_SERVER` | SQL Server host or `host\instance` (walrus) |
| `BOB_GITJOBS_DATABASE` | Database name (default `gitjobs`) |
| `BOB_GITJOBS_CONNECTION_STRING` | Optional full ADO/sqlcmd string when server+db is not enough |
| `BOB_GITJOBS_SQLITE_PATH` | CI/local sqlite file (same `Job` shape as MSSQL; not for walrus prod) |
| `BOB_GITJOBS_QUEUE_SOT` | `sql` (default when gitjobs configured) projects JSON from SQL; `file` keeps legacy `queue.json` reads |

**Publisher:** `common/scripts/gitjobs_project.py` (FR #10995) builds the
queue-shaped JSON document from SQL and writes `queue.projected.json`.

**Writers:** BobCallback / hourly resync writers (FR-2+) use the connection string
with permissions to `INSERT`/`UPDATE`/`DELETE` on `gitjobs.Job`.

**Not SQL writers on offer path:** worker seats, monitor checks; frozen
`offer_preplan` stays **json-only** (no `pyodbc` / `SqlClient`; chair Python may
project when env is set).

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