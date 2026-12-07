# Bobiverse BUILD job (FR #4006 / #4025 / #4026)

Deterministic, **zero AI tokens**. Jeeves ops run `!build`; each repo ships `.bobiverse/build.yml`.

Agent playbook: `jeeves/.grok/skills/bobiverse-build/SKILL.md` (FR #4038) --- how to read BUILD announce lines and when to `!build` again. Chair stub: `!help build` / `bobiverse-jeeves-commands`.

## Recipe (`.bobiverse/build.yml`)

| Field | Meaning |
|---|---|
| `machine` | Build host (bobiverse: `flamingo`) |
| `baseline` | Usually `last_release_tag` |
| `suites[]` | `{name, cmd, cwd, env, timeout}` — run at ref and baseline |
| `pack` | Commands + artifact globs (+ `.sha256`) |
| `release` | `github-prerelease`, never Latest; same-tag re-run uploads `--clobber` (FR #7086) |
| `install_test` | Optional follow-on (WP3) |
| `cache_dirs` | Persistent download caches |
| `max_parallel_builds` | Machine cap (default 1) |

## Classification

| Kind | Rule |
|---|---|
| `new_regression` | `FAILED`/`ERROR` nodeid at ref not in baseline (FR #5121 set difference) |
| `pre_existing` | Identical failing nodeid set at ref and baseline (not suite exit alone) |
| `flaky` | New nodeid at ref, one solo rerun at ref passes |
| `step_failure` | Pack/fetch/upload step failed |

New regressions and step failures → one intake issue each (`feature-request` + `release-blocker`), deduped by test id / error signature.

## IRC (FR #8490 / #8770 catalog)

```
!build                               list numbered catalog (name, repo, install, version->next, ref)
!build help                          usage (two BUILD_USAGE_LINES)
!build <n> [version] [ref]           build entry n; version default = next patch of latest vX.Y.Z tag; ref default = entry ref or HEAD
!build tests-only <n> [version] [ref]  suites + pack (+export), no release/install
!build dry-run <n> [version] [ref]   show plan, start nothing
!build preflight <n>                 recipe-machine env check (installed recipe; not catalog yml override)
!build status [n]                    bare = all running builds; n = that entry
!build cancel <n>                    cancel entry n (bare !build cancel frees all; ops only, FR #6715)
```

Usage reply (single source of truth):

```
build: !build | !build <n> [version] [ref] | !build tests-only|dry-run <n> [version] [ref]
build: !build preflight|status|cancel <n> | !build status | !build help  (version default: next patch)
```

Ops only (simon / bob-* ears). Catalog load is local-first (digest-home `builds-catalog.json`, then chair home; HTTP GET `/bob/v1/builds` only when both empty). List rows stay <= 400 UTF-8 bytes (`yml`/`dep`/`output` appear in dry-run only). `!build n` uses the catalog `yml` path as the recipe (optional `recipe=` on BUILD v1 for non-default paths). Blank version → next patch of latest numeric `vX.Y.Z[.W]` tag; no tags / lookup failure refuse with an explicit version required. `dep` is documentation only. Old `!build owner/repo …` is refused. No recipe → refuse. Same repo already building → refuse with running id.

**Vendored tray agents (FR #13449):** `common/defaults/builds-catalog.example.json` may list `SimonBarnett/priority-mcp`, `SimonBarnett/jeeves-mcp`, and `SimonBarnett/skills-visionary` only after each repo ships `.bobiverse/build.yml` on `main` and an operator copies verified rows into digest-home `builds-catalog.json` (or SQL). Do not seed Plan Agent until `skills-visionary` lands its recipe (tracked in `SimonBarnett/skills-visionary#305`). Re-list the catalog after add/remove so `!build n` indices stay accurate.

## Work packages

- **WP1:** recipe, classify, lock, `!build` CommandSpec/help, dry-run decide, docs
- **WP2 (FR #4025):** live runner on recipe machine (below)
- **WP3 (FR #4026):** optional INSTALL-TEST job (`!installtest`) --- see below

## WP2 runner (FR #4025)

Deterministic, injectable, **zero AI tokens**. Module: `common/scripts/bobiverse_build.py`.

### Flow

1. Chair `!build` decides and announces `BUILD v1 repos=... version=... ref=... id=b-...` on `#bobiverse` (holds `<chair home>/build-locks.json` until terminal result or cancel). Non-default catalog `yml` paths add `recipe=<rel>`; the job JSON carries `recipe_rel` for the runner. For `SimonBarnett/bobiverse`, the chair loads a local recipe when present; on a packaged install without that folder it falls back to the GitHub recipe at the requested ref (or `main`) (FR #6484 / #8770). Other repos always use the remote recipe at the catalog path.
2. Recipe machine (bobiverse: `flamingo`; digest id is `flamingo`, no DIGEST_ID_FOLD alias required) consumes the wire via `consume_build_v1` and enqueues `home/build-queue/*.json` (spawn/pack outside the chair process).
3. `BuildRunner.run()`:
   - Ensures `work_dir` / `log_dir` and recipe `cache_dirs` under `work_dir/cache` (override download/cache root with env `BOBIVERSE_DOWNLOAD_CACHE`; override BUILD work root with env `BOBIVERSE_BUILD_WORK_DIR` so `run_bobiverse_build.py` uses `$BOBIVERSE_BUILD_WORK_DIR/<version>` when `--work-dir` is absent --- FR #6479).
   - Resolves baseline (injectable; default stub tag `baseline`).
   - Runs each suite at ref and at baseline; one solo rerun on ref failure; classifies. FR #6561: the solo command keeps pytest options and runs **only** the failing nodeid (suite folder paths from the recipe are stripped so the rerun is not a second full suite).
   - FR #6564: when reading a BUILD failure excerpt, if many `FAILED` nodes share one unrelated traceback (for example every airc failure showing `test_mrb5604_...`), treat that as pre-#6561 solo-suite pollution until each node is reproduced alone --- do not open product fixes from the shared traceback alone.
   - FR #6490: suite command-not-found (Windows 9009 / `is not recognized`) is an **environment failure** — BUILD fails with a clear error and does **not** file release-blocker comments. The runner prepends `BOBIVERSE_PYTHON`'s folder (and `Scripts`) to PATH so recipe `python` matches the service interpreter.
   - Hard timeouts (FR #3965 class) via `run_command` --- kill + `timed_out` => `step_failure`.
   - Files one intake issue per `new_regression` / `step_failure` with labels `feature-request` + `release-blocker` (`file_blocker_or_dedupe`; comment if open duplicate).
   - **Pack and release only when there are no new_regression/step_failure blockers** (pre_existing / flaky do not block).
   - Pack renders `{{version}}` / `{{out_dir}}` / `{{ref}}`; verifies artifact names; optional assert cmd.
   - Release target `github-prerelease` with recipe `never_latest: true` => prerelease, never Latest. If `gh release create` reports the tag already exists, refresh assets with `gh release upload --clobber` when the existing release is still a pre-release (FR #7086); a full or Latest tag still fails `step:release`.
   - FR #7094: `!build ... --tests-only` (or `!build tests-only ...`) runs suites + pack under the same BuildLock, then skips `gh release create` / upload / MSI publish and does not file `new_regression` blockers. A release preflight (explicit version, PATH `python`, existing tag vs clobber, `gh` token source for LocalSystem) runs at the start of every real build and tests-only run.
   - FR #7103: GitHub Actions `.github/workflows/pytest-localsystem.yml` on **github-hosted** `windows-latest` (never self-hosted) runs the suites as **LocalSystem** via `Register-ScheduledTask` (`common/scripts/Invoke-BobiverseLocalSystemPytest.ps1`). PRs that touch the workflow/helper get a smoke (identity + pin tests). Full recipe suites: `workflow_dispatch` `mode=full`. No secrets in logs; no `gh release create`. Pins: `common/tests/test_fr7103_localsystem_ci.py`. Flamingo `!build` remains the recipe-machine path.
   - Zips `log_dir` to `build-logs-{version}.zip`; announce summary lines for `#bobiverse`.

FR #6491: terminal `BUILD ok|fail ... id=` frees the chair lock by id; `!build cancel` / `!build status` unchanged; stale locks (older than recipe max run) clear on the next `!build`.

FR #6558 (route claim markers under `%ProgramData%\Bobiverse\build-routes\`):

- Explicit `id=` claims are permanent (FR #5266 single-runner). A second consumer logs one `BUILD v1 route dropped as duplicate ... stale_after=never` line and returns False.
- Id-less routes (hash fallback `h-<sha16>`) expire when the marker age is **strictly greater** than the local recipe's `recipe_max_run_s` (same estimate as the FR #6491 chair stale lock). Exact threshold age stays a duplicate. Age-based expiry does **not** prove the prior runner has exited.
- Stale reclaim uses a stable never-unlinked `.reclaim.lock` in the marker directory (do not delete it) plus `os.replace`, so concurrent consumers admit exactly one reclaim.
- `consume_build_v1` emits one log line per duplicate, claim error, or reclaim when `log=` is set; the agent passes `info`.

### Test doubles

- `FakeGitHubFiler` --- in-memory `list_open_issues` / `create_issue` / `comment`.
- GitHubFiler --- live `gh issue list/create/comment` (injectable `gh_runner` for tests; MRB #4072).
- Inject `run_command_fn`, `pack_fn`, `release_fn`, `baseline_resolver` on `BuildRunner`.

### Helpers

- `render_template`, `parse_build_v1_route`, `fold_build_machine`, `is_recipe_build_machine`
- `SuiteRunResult`, `BuildReport`, `run_command(..., runner=subprocess)`

## CLI drain (FR #4025)

python common/scripts/run_bobiverse_build.py --queue-dir <home>/build-queue --repo-root <root> [--fake-filer] executes one enqueued BUILD v1 job via BuildRunner.

## WP3 INSTALL-TEST (FR #4026)

Optional follow-on after a successful BUILD. Ops-only, **zero AI tokens**.

### IRC

```
!installtest <owner/repo> <version> [tag]
!installtest dry-run <owner/repo> <version> [tag]
```

Chair decides + PM; announces `INSTALLTEST v1 repo=... version=... tag=...` on `#bobiverse` when accepted.
Requires `install_test` in `.bobiverse/build.yml` (machine, products, optional `msiexec_extra`).
Runs on `install_test.machine` (bobiverse: `flamingo`).

### Runner (`InstallTestRunner`)

1. Resolve product MSIs (`{product}-{version}.msi`) via injectable `asset_resolver` (default: ProgramData build-work/releases).
2. `msiexec /i /qn /l*v` each MSI (+ recipe `msiexec_extra` tokens).
3. Post-check keys: `service_up`, `sasl_ok`, `channels_ok`, `seat_ack` (injectable `postcheck_fn`).
4. On failure: `classify_step_failure` + WP2 `file_blocker_or_dedupe` (`feature-request` + `release-blocker`).
5. Zip evidence to `installtest-{version}-evidence.zip`; announce PASS/FAIL.

### Test doubles

Reuse WP2 `FakeGitHubFiler` / `file_blocker_or_dedupe` / `is_recipe_build_machine` / `classify_step_failure`.
Inject `msiexec_fn`, `postcheck_fn`, `asset_resolver`, `filer` on `InstallTestRunner`.

### Queue / drain (MRB #4085)

Chair announces `INSTALLTEST v1` then `consume_installtest_v1` enqueues `home/build-queue/installtest-*.json` when local matches `install_test.machine` (same fold as BUILD). Drain:

`python common/scripts/run_bobiverse_installtest.py --queue-dir <home>/build-queue --repo-root <root> [--fake-filer]`


## WP stacking (implementer)

Later BUILD work packages reuse earlier WP helpers on tip --- do not reimplement shared pieces.

- After WP2 (`FakeGitHubFiler`, `file_blocker_or_dedupe`, machine fold) is on `main`, rebase WP3 (INSTALL-TEST / `!installtest`) onto that tip and call the tip APIs instead of restoring old helper signatures.
- Collapse UTF-16 double-spaced saved sources before merge when a WP tip was saved that way.

(MRB #4086 moved out of `harvest` wrong-book; product home is this doc / skill `bobiverse-build` when present.)


