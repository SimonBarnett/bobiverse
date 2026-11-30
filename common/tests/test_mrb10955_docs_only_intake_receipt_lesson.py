"""MRB #10955: pin docs-only intake receipt harvest lesson in harvest + bob-ear.md."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
EAR_DOC = ROOT / "bob" / "docs" / "bob-ear.md"
TIP = "<!-- harvest-tip:intake-in_0fc46db1b49a4669 -->"
NEEDLE = (
    "docs-only intake receipts: pin operator playbook in harvest + bob-ear.md "
    "with contiguous hostile window test; live Build-BobEar stays on fleet box."
)


def test_mrb10955_harvest_docs_only_intake_before_eof():
    text = HARVEST.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert TIP in text
    assert NEEDLE in text
    assert text.index(TIP) < eof
    assert NEEDLE in text[text.index(TIP) : text.index(NEEDLE) + len(NEEDLE)]


def test_mrb10955_bob_ear_doc_contiguous_playbook():
    doc = EAR_DOC.read_text(encoding="utf-8")
    marker = "Docs-only intake receipts"
    assert marker in doc
    idx = doc.index(marker)
    window = doc[idx : idx + 420]
    assert "harvest/SKILL.md" in window
    assert "Build-BobEar.ps1" in window