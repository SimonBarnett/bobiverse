"""MRB #10793 pin: agentirc clipboard static guard scope matches FR #9977 pytest gate."""
from pathlib import Path

from repo_layout import ROOT

PROGRAM = ROOT / "bob" / "worker" / "dotnet" / "Program.cs"
PYTEST = ROOT / "bob" / "tests" / "test_fr9977_bob_worker_agentirc_ci.py"


def test_mrb10793_self_test_scopes_worker_dotnet_and_members_only():
    prog = PROGRAM.read_text(encoding="utf-8")
    assert "workerDotnetMarker" in prog
    assert "Program.cs" in prog
    assert 'Contains("Clipboard.", StringComparison.Ordinal)' in prog
    assert 'Contains("SendKeys.", StringComparison.Ordinal)' in prog


def test_mrb10793_pytest_excludes_program_cs_from_clipboard_scan():
    text = PYTEST.read_text(encoding="utf-8")
    assert 'path.name == "Program.cs"' in text
    assert "hosts --self-test-agentirc guard strings" in text