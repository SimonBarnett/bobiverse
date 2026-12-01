# Grok Build agent rows

## Shape

LOCKED

Primary: **service**

## Success

| id | metric | target | how measured | fail-when |
| S3 | Agent cli | Every agent `cli` is `Grok Build` except one Copilot row | `GET https://bob.ntsa.uk/bob/v1/models` field `agents[]` | A row still says `Grok`, `Cursor`, or `Opencode` |
| S4 | Bob row | Agent `Bob` with `cli` `Grok Build`, and no agent `Cursor` | Read `agents[]` on that GET | `Cursor` remains or `Bob` is missing |
| S5 | One Copilot | One agent `Copilot`. No `Copilot-MRB` and no `Copilot-PR` | Read `agents[]` on that GET | Both old rows remain |

## Goal

Point Plan, Priority, and Jeeves at `cli` `Grok Build`. Replace the Cursor agent with Bob. Collapse Copilot-MRB and Copilot-PR into one Copilot row. Remove Opencode and Opencode-Free rows.

## Deliverables

- Updated `agents[]` on `GET /bob/v1/models`.
- Note on open #11367: ear start must use agent `Copilot`, not `Copilot-MRB`, once this row exists.
- Fixture in `bob/tests/` locks S3, S4, and S5.

## Testable

The fixture agent names are Bob, Plan, Priority, Jeeves, and one Copilot. No Cursor, Opencode, Copilot-MRB, or Copilot-PR.
