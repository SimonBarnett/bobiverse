# BOB-06 / FR #8713 evidence: tray menu tree Status/Agents/Weights/About/Exit

**Issue:** https://github.com/SimonBarnett/bobiverse/issues/8713
**Slice:** Tray menu tree: Status/Agents/Weights/About/Exit (Success S1; Workers dropped — seats from bob ear)

## S1

Context menu structure matches the brief and `bob/docs/mocks/systray-agents-workers/home.html`.

## How measured

1. `bob/tray/dialogs/BobTray.cs` builds Status → Agents{Plan, Priority, Jeeves} → Weights → About → Exit (Plan is not a flat top-level sibling; no Workers submenu).
2. Shop agent seats start from the bob ear; Agents holds product agents only.
3. TipForm `Watch-BobTray.ps1` mirrors the same tree.
4. Tests: `bob/tests/test_fr8713_tray_menu_tree.py`; dump-menu pin in `test_tray_dialogs_828.py`.

## Fail-when

Flat Plan sibling or missing Weights/Exit.
