Depends-on: #14537

# Vendor Ask agent

Refs #14537 #14538

Copy the `AskAgent.exe` release into `vendor/ask` and start it from the tray and the Start menu.

## Ultimate objective

The tray Agents menu and the Start menu both launch `vendor/ask/AskAgent.exe` and show the question mark embedded in that exe.

## Shape

LOCKED

Primary: app

## Success

| id | metric | target | how measured | fail-when |
| --- | --- | --- | --- | --- |
| S4 | Tray and Start menu | both entries start `vendor/ask/AskAgent.exe` | `pytest common/tests/test_ask_agent_vendor.py` | either entry is missing, either entry points at a different file, or the pack succeeds while the exe is missing without the test-only skip |

## Stack

The bobiverse pack copies the `ask-v*` GitHub release asset. The tray and Start menu shortcut use the icon embedded in that exe. `agentbase-cli` is copied beside it the same way as the other fleet agents.

## Architecture

`SimonBarnett/ask-mcp` issue #2 publishes the exe. This repo only vendors that file and adds the two launchers.

Caption: the vendored exe feeds the tray and the Start menu.

```mermaid
flowchart LR
  rel --> vendor
  vendor --> tray
  vendor --> startMenu
```

## Mocks

`docs/mocks/ask-tray/home.html`, `empty.html`, and `error.html`.
