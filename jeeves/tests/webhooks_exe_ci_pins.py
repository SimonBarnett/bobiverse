"""Explicit pytest pins for build-webhooks-exe (FR #13896).

Do not glob test_*webhook*.py in the workflow; that pulls monitor-heal and chair-offer
suites that belong on build-jeeves or monitor CI, not the webhooks.exe freeze job.
"""
from __future__ import annotations

from repo_layout import ROOT

# Repo-relative paths; keep sorted for stable diffs.
WEBHOOKS_EXE_CI_PYTEST_PATHS: tuple[str, ...] = (
    "common/tests/test_fr13654_pool_merge_keeps_worker_row.py",
    "common/tests/test_fr13884_gitcust_save_sql_upsert.py",
    "common/tests/test_fr9982_gitcust_webhook.py",
    "common/tests/test_github_db_webhook.py",
    "jeeves/tests/test_fr13762_webhooks_exe_bobreport_paths.py",
    "jeeves/tests/test_fr7465_webhooks_ci.py",
    "jeeves/tests/test_webhooks_exe_split.py",
    "jeeves/tests/test_webhooks_in_jeeves.py",
)

# Must never be swept in by a lazy webhook filename glob.
WEBHOOKS_EXE_CI_EXCLUDED_GLOB_HITS: tuple[str, ...] = (
    "jeeves/tests/test_fr9836_health_heal_webhooks.py",
    "jeeves/tests/test_fr9826_webhooks_up_with_chair.py",
)


def pytest_argv() -> list[str]:
    out: list[str] = []
    for rel in WEBHOOKS_EXE_CI_PYTEST_PATHS:
        path = ROOT / rel.replace("/", "\\") if "\\" not in rel else ROOT / rel
        if not path.is_file():
            raise FileNotFoundError(rel)
        out.append(str(path))
    return out