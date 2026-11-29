## Lesson

- **Seat tool wedge (monitoring 2026-11-29):** stuck `git.exe` / `python.exe` / extra `powershell.exe` / `dotnet` text hosts with no stdout — do not spawn another PowerShell (taskkill/finish hosts wedge too). The already-live supervisor must reap stuck children and file intake with a scrubbed stdout tail after >3m silence on an open ACK. CIM queries need a deadline. Seat git: `GIT_PAGER=cat` and a bounded kill window (e.g. 3 minutes).
