"""MRB #14176 MOVED: airc cloud pytest TMP/TEMP playbook lives in bobiverse-bob-job-mrb, not harvest."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HARVEST = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
JOB_MRB = ROOT.parent / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
NEEDLE = "Airc MRB cloud pytest tmp (FR #14171 / MRB #14173 / intake in_ens_24f930dab423)"


def _utf8_no_bom(path: Path) -> str:
    raw = path.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf"), path
    assert raw.endswith(b"\n"), path
    return raw.decode("utf-8")


def test_mrb14176_airc_cloud_pytest_tmp_in_job_mrb_skill():
    text = _utf8_no_bom(JOB_MRB)
    idx = text.index(NEEDLE)
    window = text[idx : idx + 520]
    assert "writable directory under the MRB job worktree" in window
    assert "FR #2655" in window
    assert "pytest-windows" in window
    assert "in_ens_24f930dab423 MOVED from harvest PR #14176" in text


def test_mrb14176_airc_cloud_pytest_tmp_absent_from_harvest_skill():
    text = _utf8_no_bom(HARVEST)
    assert NEEDLE not in text
    assert "cloud seat default pytest `tmp_path` under `C:\\pt` denies teardown" not in text
