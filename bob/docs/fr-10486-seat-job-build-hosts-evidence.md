# FR #10486 evidence

`bob_worker.ensure_seat_kill_job` assigns the seat root (`bob-worker.exe`) to the existing `OwnedJob` (kill-on-close, no breakaway) before `default_spawn` and at `run_agent` start. `default_spawn` still assigns the agent `Popen`; grandchildren spawned by git/python/dotnet under the seat should stay in the same job and die when the seat exits.

## Why

Stuck or killed seats left orphan `git.exe`, `python.exe`, `powershell.exe`, `dotnet.exe`, `VBCSCompiler.exe`, `MSBuild.exe`, and `TextTransform.exe` because only the agent process was assigned to the job.

## Probe (Windows)

```text
python -m pytest -q bob/tests/test_fr10486_seat_job_kills_build_hosts.py
```

The live probe kills the parent job and asserts the stamped grandchild `python` pid is gone from `tasklist`.

## Tests

`python -m pytest -q bob/tests/test_fr10486_seat_job_kills_build_hosts.py`