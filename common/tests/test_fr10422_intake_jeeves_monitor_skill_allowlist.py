"""FR #10422: intake webhook must allow jeeves monitor skill book paths (bobcallback #10422)."""
from __future__ import annotations

import harvest_lesson_tip

MONITOR_SKILL = "jeeves/.grok/skills/bobiverse-jeeves-monitor/SKILL.md"


def test_fr10422_jeeves_monitor_skill_md_allowed():
    assert harvest_lesson_tip.harvest_lesson_path_allowed(MONITOR_SKILL)
    harvest_lesson_tip.assert_lesson_files_allowlist([{"path": MONITOR_SKILL}])


def test_fr10422_regression_vs_common_only_allowlist():
    """FR #10373 common-only allowlist rejected this path (intake in_d0808e68e1174718)."""
    assert harvest_lesson_tip.harvest_lesson_path_allowed(MONITOR_SKILL)


def test_fr10422_mrb_jeeves_product_prefix_allowlists_monitor_book():
    """Hostile: product allowlist must keep jeeves/ prefix (FR #10406); path is book-specific."""
    assert "jeeves/.grok/skills/" in harvest_lesson_tip.PRODUCT_SKILL_PREFIXES
    assert harvest_lesson_tip.harvest_lesson_path_allowed(MONITOR_SKILL)