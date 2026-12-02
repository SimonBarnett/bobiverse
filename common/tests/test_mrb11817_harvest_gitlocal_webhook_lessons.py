"""MRB #11817: pin IIS gitlocal/mcp harvest tips (intake in_7f2d / in_033a / in_ens_d1f0)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

PINS = (
    (
        "<!-- harvest-tip:intake-in_7f2d149654ef4b0e -->",
        "When www docs a non-/bob/v1 path, add a Bob*Webhook row to BobOwnedRuleNames "
        "and web-routes skill in the same PR",
    ),
    (
        "<!-- harvest-tip:intake-in_033aa6a8c81842fe -->",
        "Add BobGitlocalWebhook/BobMcpWebhook to Install-BobWebhooks.ps1 when public 404",
    ),
    (
        "<!-- harvest-tip:intake-in_ens_d1f01e651b7e -->",
        "After IIS rewrite lands, grep bobcallback gitlocal allow check vs client_address",
    ),
)


def test_mrb11817_gitlocal_webhook_lessons_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    for anchor, needle in PINS:
        assert text.count(anchor) == 1, anchor
        start = text.index(anchor)
        assert start < eof, anchor
        window = text[start : start + max(400, len(needle) + 64)]
        assert needle in window, (anchor, needle)