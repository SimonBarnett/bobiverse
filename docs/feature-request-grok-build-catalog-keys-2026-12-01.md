# Grok Build catalog keys

## Shape

LOCKED

Primary: **service**

## Success

| id | metric | target | how measured | fail-when |
| S1 | CLI keys | `clis` has only `Grok Build` and `Copilot` | `GET https://bob.ntsa.uk/bob/v1/models` and read `clis` keys | `Grok`, `Cursor`, or `Opencode` remains a key |
| S2 | Model union | `Grok Build.models` keeps every pre-cutover `Grok` and `Cursor` model id | Diff fixture `bob/tests/` against `Grok Build.models` | A prior model id is missing |

## Goal

Replace `clis.Grok` and `clis.Cursor` with one `Grok Build` object. Drop `clis.Opencode`. Leave `clis.Copilot`.

## Deliverables

- Producer of `GET|PUT /bob/v1/models` emits only those two CLI keys.
- `POST /bob/v1/models/refresh` writes discovered models under `Grok Build`, not under `Grok` or `Cursor`.
- A fixture test in `bob/tests/` locks S1 and S2.

## Testable

`python bob/tests/` catalog fixture exits 0 when keys are `Grok Build` and `Copilot` and the model-id union is complete.
