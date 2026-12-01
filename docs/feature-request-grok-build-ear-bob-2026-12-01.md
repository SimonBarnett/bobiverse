# Ear starts Bob on Grok Build

## Shape

LOCKED

Primary: **service**

## Success

| id | metric | target | how measured | fail-when |
| S8 | Ear starts Bob | The ear start log names agent Bob and the Grok Build CLI | `bob/tests/` start log contains agent Bob and the Grok Build exe path | The ear still launches the Cursor CLI or `grok.exe` |

## Goal

The bob ear's standard seat start launches agent Bob on the Grok Build CLI. There is no Grok-versus-Cursor picker.

## Deliverables

- Start path reads agent `Bob` and `cli` `Grok Build` from `GET /bob/v1/models`.
- Missing `Grok Build` fails the start and names the missing CLI. It does not fall back to `grok.exe` or the Cursor CLI.

## Testable

`bob/tests/` start record contains agent `Bob` and the Grok Build executable. A fixture without that CLI fails the start.
