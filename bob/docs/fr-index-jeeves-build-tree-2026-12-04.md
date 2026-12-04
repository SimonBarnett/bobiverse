# FR index: Jeeves !build numbered tree

Theme vision: `bob/docs/vision-jeeves-build-tree-2026-12-04.md`

Digest and child issue numbers are filled in the same turn they are opened. This file is an index. It is not a vision pack.

| code | slice | depends-on | issue |
|------|-------|------------|-------|
| D0 | fr-digest, not a job | (none) | #13149 |
| A | Persist Code on gitjobs.Build and seed the tree | #13149 | #13150 |
| B | Parse !build code and dispatch one workflow | #13149, #13150 | #13151 |
| D | /gitlocal stores workflow_run and serves GET | #13149, #13150 | #13152 |
| C | Chair GET /gitlocal on a 60 second timer | #13149, #13152 | #13153 |
| H | Unpublished dependencies first | #13149, #13151, #13153 | #13154 |
| E | GET failure files one FIX | #13149, #13153 | #13155 |
| G | GET success announces the code | #13149, #13153 | #13156 |
| F | GET FIX-closed re-dispatches once | #13149, #13155, #13154 | #13157 |
