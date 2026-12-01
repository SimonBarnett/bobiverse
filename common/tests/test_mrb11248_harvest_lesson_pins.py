"""MRB #11248: harvest intake lessons — no MRB playbooks in harvest book; pin seats meta + dotnet PATH."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

FORBIDDEN_MRB_PLAYBOOK = "DIRTY MRB:"
SEATS_META = (
    "Intake harvest tips for !seats must cite !seats ON|OFF|<n> and run/seats-drain (FR #11070)"
)
DOTNET_PATH = (
    "When PATH lists dotnet.exe before the SDK install, probe --list-sdks and prefer 8.x"
)


def _harvested_chunk() -> str:
    raw = SKILL.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    idx = text.index("## Harvested lessons (intake)")
    return text[idx:]


def test_mrb11248_no_mrb_playbook_in_harvest_book():
    chunk = _harvested_chunk()
    assert FORBIDDEN_MRB_PLAYBOOK not in chunk


def test_mrb11248_seats_meta_lesson_contiguous():
    chunk = _harvested_chunk()
    assert SEATS_META in chunk


def test_mrb11248_dotnet_path_lesson_contiguous():
    chunk = _harvested_chunk()
    assert DOTNET_PATH in chunk