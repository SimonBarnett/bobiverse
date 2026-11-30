"""FR #963: ensure ``repo_layout`` imports without root conftest / without common/tests in sparse trees.

Canonical module: ``common/scripts/repo_layout.py`` (present when ``common/scripts`` is checked out).
"""
from __future__ import annotations

import sys
from pathlib import Path

_repo = Path(__file__).resolve().parents[2]
for _p in (
    _repo / "common" / "scripts",
    _repo / "common" / "tests",
    _repo / "airc" / "scripts",
    _repo / "bob" / "scripts",
    _repo / "jeeves" / "scripts",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

# FR #10027: legacy WCF SOAP prepare is opt-in; most wcf prepare tests predate the gate.
_WCF_PREPARE_OPTIN_MODULES = frozenset(
    {
        "test_fr6073_wcf_prepare_eform_scope.py",
        "test_fr6079_wcf_prepare_sdk_scope.py",
        "test_fr6097_wcf_eform_reply_shape.py",
        "test_fr6108_prepare_scope.py",
        "test_fr6113_wcf_form_error.py",
    }
)


import pytest


@pytest.fixture(autouse=True)
def _optin_wcf_prepare(request, monkeypatch):
    mod_file = getattr(getattr(request, "module", None), "__file__", "") or ""
    if Path(mod_file).name in _WCF_PREPARE_OPTIN_MODULES:
        monkeypatch.setenv("AIRC_PRIORITY_WCF_PREPARE", "1")
