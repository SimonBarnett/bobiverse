# Airc webhook insert

Repo: `SimonBarnett/bobiverse`.

Depends-on: (none)

## Objective

A Priority ERP run walks the whole selected tree, with no 5000-step stack cap, and every reached object is stored as relational rows in the walrus `\bob` git database so an agent can use them as context.

## Success

| id | metric | target | how measured | fail-when |
|----|--------|--------|--------------|-----------|
| S1 | Whole-tree send | one envelope per kind, no 5000 cap, links present | `pytest bob/tests/test_airc_kind_routes.py` | walk stops at 5000, stack is stored, or a trigger post has no form link |
| S2 | Relational rows | URL-scoped Priority-shaped tables, trigger body once, snapshot columns set | `pytest bob/tests/test_airc_schema.py` | two customers share one form row, trigger text is on the line, or `snapshot_at` is missing |
| S3 | Agent context | a read returns the procedure, columns, triggers, and interfaces for one URL | `pytest bob/tests/test_airc_context_read.py` | rows exist and the read does not return that tree |

## Shape

Primary: service

LOCKED

## Stack

Python `bobcallback` on `127.0.0.1:7700`, IIS rewrite for `^bob/v1/airc`. Priority DBI sends JSON. Rows live in the walrus `\bob` git database. No new host and no shared secret.

## Architecture

Priority sends one envelope per kind. Bob stores those rows. It does not receive or store the stack.

The route that accepts a procedure envelope and writes relational rows.

```mermaid
sequenceDiagram
  participant WindBI as WindBIScript
  participant IIS as BobIIS
  participant CB as BobCallback
  participant Store as WalrusBobGitDb
  WindBI->>IIS: POST /airc/procedure
  IIS->>CB: rewrite to :7700
  CB->>Store: insert rows
  CB-->>WindBI: JSON error empty or short
```

Response JSON has key `error`. Empty `error` is accept. Non-empty `error` is at most 64 characters.

### Tables

Third normal form. Column lists copy the Priority table of the same name. Every kind table adds `installation_url`, `snapshot_at`, and `taken_by`.

- `installation` — `url` primary key
- `exec` — copy of `EXEC`. Primary key `(installation_url, exec)`
- `formlinks`, `formjoins`, `formclmns`, `catalog`, `columns`
- `progparam`, `programs`, `programstext`, `repclmns`, `repclmnstext`, `menu`
- `triggers` — copy of `TRIGGERS` per installation
- `trigger_code` — body once, keyed by hash
- `formtrigtext` and `formcltrigtext` — `trigger_code_id` instead of `text`

### Endpoints

- `POST /bob/v1/airc/procedure`
- `POST /bob/v1/airc/form`
- `POST /bob/v1/airc/interface`
- `POST /bob/v1/airc/report`
- `POST /bob/v1/airc/action`
- `POST /bob/v1/airc/include`
- `POST /bob/v1/airc/triggers`
- `POST /bob/v1/airc/columns`
- `POST /bob/v1/airc/steps`
- `POST /bob/v1/airc/links`

Example `POST /bob/v1/airc/procedure`:

```json
{"installation_url":"https://acme.priority.example","exec":1001,"ename":"ZMER_WWWSHOWSERIAL","type":"P","title":"Show serial","snapshot_at":"2026-12-14T11:30:00Z","taken_by":"TABULA"}
```

Example `POST /bob/v1/airc/form`:

```json
{"installation_url":"https://acme.priority.example","exec":2002,"ename":"ORDERS","type":"F","title":"Orders","snapshot_at":"2026-12-14T11:30:00Z","taken_by":"TABULA"}
```

Example `POST /bob/v1/airc/triggers`:

```json
{"installation_url":"https://acme.priority.example","form":2002,"trig":17,"trigname":"CHECKSERIAL","textline":1,"incform":0,"trigger_code_id":"9f3a","snapshot_at":"2026-12-14T11:30:00Z","taken_by":"TABULA"}
```

Trigger body, stored once:

```json
{"trigger_code_id":"9f3a","body":":OK = 1;"}
```

## Screens

No product UI. Stub HTML is in `bob/docs/mocks/airc-webhook/` so the vision-pack check has `home.html`, `empty.html`, and `error.html`.

## Children

- #14731 FR-A kind routes and row insert
- #14734 FR-B IIS rewrite
- #14732 FR-C Priority DBI send
- #14733 FR-D SQL table install
