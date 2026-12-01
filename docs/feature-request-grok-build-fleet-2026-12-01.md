# Grok Build fleet CLI

## Outcome

Every fleet machine starts work through the unified Grok Build CLI. `GET https://bob.ntsa.uk/bob/v1/models` lists that CLI plus Copilot only. The bob ear starts Bob on Grok Build. OpenCode, the tray Workers submenu, and the tray digest Copilot area are gone. The ear creates Copilot seats when tokens are available (#11362).

Home repo: SimonBarnett/bobiverse. Index: `docs/fr-index-grok-build-fleet-2026-12-01.md`.

## Shape

LOCKED

Primary: **app**

The tray and the CLI the bob ear starts are the product. `GET|PUT /bob/v1/models` and `POST /bob/v1/models/refresh` are delivery.

## Success

| id | metric | target | how measured | fail-when |
| S1 | CLI keys | `clis` has only `Grok Build` and `Copilot` | `GET https://bob.ntsa.uk/bob/v1/models` and read `clis` keys | `Grok`, `Cursor`, or `Opencode` remains a key |
| S2 | Model union | `Grok Build.models` equals the union of the pre-cutover `Grok` and `Cursor` model ids | Diff a saved pre-cutover fixture in `bob/tests/` against the live `Grok Build` object | A prior model id is missing |
| S3 | Agent cli | Every agent `cli` is `Grok Build` except the one Copilot row | Read `agents[]` on that GET | A row still says `Grok`, `Cursor`, or `Opencode` |
| S4 | Bob row | One agent `Bob` with `cli` `Grok Build`, and no agent `Cursor` | Read `agents[]` on that GET | `Cursor` remains or `Bob` is missing |
| S5 | One Copilot | One agent `Copilot`. No `Copilot-MRB` and no `Copilot-PR` | Read `agents[]` on that GET | Both old rows remain |
| S6 | No OpenCode | No OpenCode agent rows, menu, dialog, or keys button | GET `agents[]` and the tray menu | OpenCode can still be started from the tray |
| S7 | No Workers menu | The submenu that starts Grok, Cursor, or OpenCode is absent | Open the tray menu | That submenu is present |
| S8 | Ear starts Bob | The ear start log names agent Bob and the Grok Build CLI | `bob/tests/` start log contains agent Bob and the Grok Build exe path | The ear still launches the Cursor CLI or `grok.exe` |
| S9 | Fleet binary | Each digest machine starts seats with the Grok Build CLI | Per-machine command resolution recorded in `bob/tests/` or the install log | A digest machine still starts `grok.exe` or the Cursor CLI |
| S10 | No Copilot tray area | The tray digest shows no Copilot family, bar, or task lines | `docs/mocks/grok-build-fleet/home.html` and `bob/tray/tools/Watch-BobTray.ps1` contain no Copilot fuel family row | The tray still paints Copilot pool or task lines |

Open #11367 requires start model `Copilot-MRB`. S5 replaces that id with one `Copilot` row. Do not leave both ids required.

## Stack

Windows fleet, SimonBarnett/bobiverse, tray plus `Watch-BobTray.ps1`, existing models webhook. No new repo and no new website.

## Architecture

Catalog keys after cutover. Only Copilot jobs use the Copilot CLI.

```mermaid
flowchart LR
  ear[Bob ear] --> bobSeat[Bob on Grok Build]
  catalog["GET /bob/v1/models"]
  bobSeat --> catalog
  copilotJob[Copilot job] --> catalog
  catalog --> gb[CLI Grok Build]
  catalog --> cop[CLI Copilot]
```

Refresh writes the document. Tray and ear read it.

```mermaid
flowchart LR
  machine[Fleet machine refresh] --> post["POST /bob/v1/models/refresh"]
  post --> doc["GET /bob/v1/models"]
  doc --> tray[Bob tray]
  doc --> ear[Bob ear]
```

Seat start after the Workers submenu is gone.

```mermaid
flowchart TD
  ear[Bob ear start] --> bob[Agent Bob]
  bob --> gb[Grok Build CLI]
  cop[Copilot job start] --> copCli[Copilot CLI]
```

## UI

Wireframes: `docs/mocks/grok-build-fleet/home.html`, `empty.html`, `error.html`.

Weights shows two CLIs, `Grok Build` and `Copilot`.

## Out of scope

The 7 Dec 2026 `@Cursor` to `@Build` mention tag stays UNKNOWN.
