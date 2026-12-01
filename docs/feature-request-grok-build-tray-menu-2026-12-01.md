# Tray without Workers or OpenCode

## Shape

LOCKED

Primary: **app**

## Success

| id | metric | target | how measured | fail-when |
| S6 | No OpenCode | Tray has no OpenCode menu, dialog, or keys button | Tray menu matches `docs/mocks/grok-build-fleet/home.html` | OpenCode can still be started from the tray |
| S7 | No Workers menu | The submenu that starts Grok, Cursor, or OpenCode is absent | Open the tray menu | That submenu is present |

## Goal

Remove the Workers submenu and the OpenCode keys dialog from the Bob tray.

## Deliverables

- `Watch-BobTray.ps1` and the compiled tray menu no longer list Workers, Grok, Cursor, or OpenCode as start choices.
- Weights still follows `GET /bob/v1/models` (two CLIs).
- Mocks stay in `docs/mocks/grok-build-fleet/`.

## Testable

A tray menu fixture or menu-source check exits 0 when the strings for the Workers submenu and the OpenCode keys button are absent.
