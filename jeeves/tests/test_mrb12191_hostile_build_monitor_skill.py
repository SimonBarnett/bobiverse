"""MRB #12191: bobiverse-jeeves-build-monitor skill vs gitjobs.Ci schema."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = (
    ROOT
    / "jeeves"
    / ".grok"
    / "skills"
    / "bobiverse-jeeves-build-monitor"
    / "SKILL.md"
)
DDL = ROOT / "jeeves" / "sql" / "gitjobs" / "014_ci.sql"

SEED = "bobiverse-jeeves-build-monitor"
CI_COLUMNS = (
    "UpdatedAtUtc",
    "Status",
    "Conclusion",
    "HeadSha",
    "ExternalId",
    "HtmlUrl",
)


def _utf8(path: Path) -> str:
    raw = path.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf"), f"BOM in {path}"
    return raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")


def test_mrb12191_skill_path_and_frontmatter():
    assert SKILL.is_file()
    text = _utf8(SKILL)
    assert text.startswith("---\n")
    assert re.search(rf"^name: {SEED}\n", text, re.M)
    assert SKILL.parent.name == SEED
    for dep in ("bobiverse-jeeves-agent-build", "bobiverse-jeeves-agent-install"):
        assert f"- {dep}" in text


def test_mrb12191_skill_sql_matches_ci_schema_and_webhook_shape():
    skill = _utf8(SKILL)
    ddl = _utf8(DDL)
    for col in CI_COLUMNS:
        assert col in skill, col
        assert col in ddl, col
    assert "gitjobs.Ci" in skill
    assert "c.Source = 'workflow_run'" in skill
    assert "c.Name = 'build-jeeves'" in skill
    assert "git merge-base --is-ancestor" in skill
    assert "completed" in skill and "success" in skill
    assert "github_db_webhook" in skill or "POST /bob/v1/git" in skill
    assert "gh run list -R" not in skill


def test_mrb12191_skill_points_install_gate_not_local_compile():
    text = _utf8(SKILL)
    assert "Install-JeevesWalrusWinRm.ps1" in text or "bobiverse-jeeves-agent-install" in text
    assert "Never compile" in text or "never compile" in text.lower()