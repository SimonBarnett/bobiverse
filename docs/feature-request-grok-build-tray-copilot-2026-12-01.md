# Tray digest has no Copilot area

## Shape

LOCKED

Primary: **app**

## Success

| id | metric | target | how measured | fail-when |
| S10 | No Copilot tray area | The tray digest shows no Copilot family, bar, or task lines | `docs/mocks/grok-build-fleet/home.html` and `bob/tray/tools/Watch-BobTray.ps1` contain no Copilot fuel family row | The tray still paints Copilot pool or task lines |

## Goal

Remove the Copilot area from the systray digest. The bob ear creates Copilot seats when tokens are available. That start path stays on digest #11362. This slice does not paint seats and does not start them.

## Deliverables

- `Rebuild-BobTrayTiles` no longer adds the Copilot family header, remaining bar, or `digest.copilot.tasks` lines.
- The tray mock shows no Copilot area.

## Testable

A tray-source check exits 0 when `Add-BobTrayFuelFamilyRow` is not called with family `copilot`.
