"""FR #14871: map job-kind tokens to bobiverse skill-dag ids (bob-mcp + bob_mcp)."""
from __future__ import annotations

import re

JOB_SEEDS = {
    "FR": "bobiverse-bob-job-fr",
    "MRB": "bobiverse-bob-job-mrb",
    "UAT": "bobiverse-bob-job-uat",
    "FIX": "bobiverse-bob-job-fr",
}

_TOKEN_RE = re.compile(r"[a-z0-9]+", re.IGNORECASE)


def map_job_seed(seed: str) -> str:
    """Return a catalog skill id for FR/MRB/UAT/FIX tokens, else the trimmed seed."""
    raw = str(seed or "").strip()
    if not raw:
        return raw
    if raw in JOB_SEEDS.values():
        return raw
    for part in _TOKEN_RE.findall(raw):
        key = part.upper()
        if key in JOB_SEEDS:
            return JOB_SEEDS[key]
    return raw