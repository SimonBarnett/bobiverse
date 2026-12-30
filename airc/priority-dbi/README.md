# Priority DBI airc webhook send (FR #14732)

`BOBAIRC_SEND.w` is a WINDBI procedure that walks the selected Priority exec tree
without a 5000-step stack cap and POSTs one JSON envelope per row to
`https://bob.ntsa.uk/bob/v1/airc/<kind>`. The Priority stack is never sent.

## Procedure inputs

| variable | meaning |
|----------|---------|
| `INSTALL_URL` | HTTPS installation base URL stored as `installation_url` on every post |
| `ROOT_EXEC` | Root `EXEC` id for the tree walk (0 = use current procedure context exec) |

## Kinds posted

`procedure`, `form`, `interface`, `report`, `action`, `include`, `triggers`,
`columns`, `steps`, `links` — one POST per kind endpoint per row.

## Host install

From an elevated shell on the Priority host (or via airc remote):

```powershell
cd <ai root>\airc
.\scripts\Install-AircPriorityDbiSend.ps1 -PriorityRoot 'E:\priority\system'
```

The script copies `priority-dbi\BOBAIRC_SEND.w` into the Priority system procedures
folder and prints the WINDBI `ACTIVATE` step for the operator.