# Install Grok Build on digest machines

## Shape

LOCKED

Primary: **service**

## Success

| id | metric | target | how measured | fail-when |
| S9 | Fleet binary | Each machine in the fleet digest starts seats with the Grok Build CLI | Install log or `bob/tests/` command check per digest machine | A digest machine still starts `grok.exe` or the Cursor CLI |

## Goal

Install the published Grok Build CLI on every machine that appears in the fleet digest, and stop seat starts from calling `grok.exe` or the Cursor CLI.

## Deliverables

- An install step the fleet already uses (no new download host and no private fork).
- A check that records the resolved CLI per digest machine.
- Old start commands are not the ear invoke path.

## Testable

The check exits 0 only when every digest machine resolves the Grok Build CLI and the recorded start command is not `grok.exe` and not the Cursor CLI.
