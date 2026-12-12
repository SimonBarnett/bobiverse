"""FR #14470: bobiverse-jeeves-agent-web-routes must map to jeeves/.grok path (not common stub)."""
from __future__ import annotations

from pathlib import Path

import intake
from repo_layout import ROOT

CANONICAL = "jeeves/.grok/skills/bobiverse-jeeves-agent-web-routes/SKILL.md"
BOOK = "bobiverse-jeeves-agent-web-routes"


def test_fr14470_resolve_explicit_book_uses_jeeves_canonical_path():
    book, path = intake.resolve_skill_book(
        skill_book=BOOK,
        title="harvest: web routes lesson",
        body="Lessons:\n- BobReportWebhook path match\n",
        repo="SimonBarnett/bobiverse",
    )
    assert book == BOOK
    assert path == CANONICAL
    assert not path.startswith("common/")


def test_fr14470_named_book_in_body_beats_generic_jeeves_inference():
    body = "Lessons:\n- x\n\nDurable home is bobiverse-jeeves-agent-web-routes\n"
    book, path = intake.resolve_skill_book(
        skill_book="harvest",
        title="harvest: session",
        body=body,
        repo="SimonBarnett/bobiverse",
    )
    assert book == BOOK
    assert path == CANONICAL


def test_fr14470_canonical_skill_exists_on_main_tree():
    assert (ROOT / CANONICAL).is_file(), "FR #8782 canonical book must exist"