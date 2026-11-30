"""FR #9133 / AIRC-HIDE-05: VISION + skills + ops docs match MMC hide / no nssm host."""
from __future__ import annotations

import re
from pathlib import Path

from repo_layout import ROOT

VISION = ROOT / "airc" / "VISION.md"
OPS = ROOT / "airc" / "docs" / "airc-ops.md"
AGENTS = ROOT / "airc" / "AGENTS.md"
SKILL_MAIN = ROOT / "airc" / ".grok" / "skills" / "bobiverse-airc" / "SKILL.md"
SKILL_TROUBLE = ROOT / "airc" / ".grok" / "skills" / "bobiverse-airc-troubleshooting" / "SKILL.md"
FR = ROOT / "airc" / "docs" / "feature-request-airc-hide-05-docs-skills-2026-11-22.md"
INDEX = ROOT / "airc" / "docs" / "fr-index-airc-hide-services-msc-2026-11-22.md"

SO_MMC_HIDE = "stackoverflow.com/questions/25736268"


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def _s1_how_measured(vision: str) -> str:
    for line in vision.splitlines():
        if line.startswith("| S1 |"):
            parts = [c.strip() for c in line.split("|")]
            # | id | metric | target | how measured | fail-when |
            if len(parts) >= 6:
                return parts[4]
    raise AssertionError("VISION S1 row not found")


def test_fr9133_vision_index():
    assert "AIRC-HIDE-05" in _read(FR)
    assert "9133" in _read(INDEX)


def test_fr9133_vision_s1_uses_helper_not_get_service_sole():
    t = _read(VISION)
    how = _s1_how_measured(t)
    assert "Invoke-AircServiceControl" in how
    assert "AIRC-HIDE-01" in how or "9133" in t or "AIRC-HIDE-05" in t
    assert not re.search(r"how measured.*Get-Service Airc`;", t, re.I)
    assert "Get-Service Airc`" not in how or "not" in how.lower()


def test_fr9133_vision_native_host_not_nssm_required():
    t = _read(VISION)
    assert "FR #9133" in t or "AIRC-HIDE-05" in t
    hybrid = t[t.index("Hybrid note") : t.index("LOCKED", t.index("Hybrid note") + 1)]
    assert "NSSM" not in hybrid or "no nssm" in t.lower() or "native" in hybrid.lower()
    stack = t[t.index("## Stack") : t.index("LOCKED", t.index("## Stack") + 1)]
    assert "native" in stack.lower() or "no nssm" in stack.lower()
    arch = t[t.index("## Architecture") : t.index("Trust:", t.index("## Architecture"))]
    assert "NSSM" not in arch.split("Install / upgrade")[0]


def test_fr9133_docs_cite_so_mmc_hide():
    for p in (VISION, OPS, SKILL_MAIN):
        assert SO_MMC_HIDE in _read(p), p.name


def test_fr9133_skill_main_scm_visibility_notes():
    t = _read(SKILL_MAIN)
    assert "FR #9133" in t or "AIRC-HIDE-05" in t
    low = t.lower()
    assert "services.msc" in low
    assert "task manager" in low
    assert "airc.exe" in low
    assert "out of scope" in low or "out-of-scope" in low
    assert "nssm" in low  # must document no-nssm, not omit the word entirely
    assert "no nssm" in low or "not require" in low or "native scm" in low
    assert "Invoke-AircServiceControl" in t


def test_fr9133_skill_troubleshooting_helper_status():
    t = _read(SKILL_TROUBLE)
    assert "FR #9133" in t or "AIRC-HIDE-05" in t
    assert "Invoke-AircServiceControl" in t
    assert "Services.msc" in t or "services.msc" in t.lower()
    assert SO_MMC_HIDE in t


def test_fr9133_airc_ops_operator_smoke():
    t = _read(OPS)
    assert "FR #9133" in t or "AIRC-HIDE-05" in t
    smoke = t[t.index("## Operator smoke") : t.index("## Verify")]
    assert "Invoke-AircServiceControl" in smoke
    assert "Get-Service Airc`" not in smoke.split("Invoke-AircServiceControl")[0]


def test_fr9133_agents_common_ops():
    t = _read(AGENTS)
    assert "Invoke-AircServiceControl" in t
    assert "Get-Service Airc`" not in t.split("Common ops")[1].split("## Do not")[0]


def test_fr9133_vision_ascii_no_emdash():
    raw = VISION.read_bytes()
    assert "\u2014" not in raw.decode("utf-8")