"""MRB #11695: pin harvest lessons in_ens_623dcc22b8f3 and in_ens_3d22726f99ad (FR class)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST_SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP_MODELS = "<!-- harvest-tip:intake-in_ens_623dcc22b8f3 -->"
NEEDLE_MODELS = (
    "When BOB_GITJOBS_SERVER is set, GET /bob/v1/models must answer from "
    "gitjobs.AgentModel and CliModel"
)

TIP_NOT_RUN = "<!-- harvest-tip:intake-in_ens_3d22726f99ad -->"
NEEDLE_NOT_RUN = (
    "When a cloud seat is offered a job it already closed, send NACK and "
    "reason=not-run. Do not resend the old DONE line."
)

TIP_FORBIDDEN = "<!-- harvest-tip:intake-in_ens_315df22e82b5 -->"


def test_mrb11695_harvest_gitjobs_models_lesson_contiguous():
    text = HARVEST_SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count(TIP_MODELS) == 1
    assert text.count(NEEDLE_MODELS) == 1
    start = text.index(TIP_MODELS)
    window = text[start : start + max(500, len(NEEDLE_MODELS) + 128)]
    assert "BobWebhooks is replaced" in window


def test_mrb11695_harvest_same_closed_nack_lesson_contiguous():
    text = HARVEST_SKILL.read_text(encoding="utf-8")
    assert text.count(TIP_NOT_RUN) == 1
    assert text.count(NEEDLE_NOT_RUN) == 1
    start = text.index(TIP_NOT_RUN)
    window = text[start : start + max(400, len(NEEDLE_NOT_RUN) + 64)]
    assert "reason=not-run" in window


def test_mrb11695_harvest_lacks_mrb_followup_fr_close_tip():
    """CAST IRON: MRB follow-up lesson lives in bobiverse-bob-job-mrb only (FR #11653)."""
    text = HARVEST_SKILL.read_text(encoding="utf-8")
    assert TIP_FORBIDDEN not in text