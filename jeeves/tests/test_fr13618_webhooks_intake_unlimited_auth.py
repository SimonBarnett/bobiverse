"""FR #13618: webhooks.md auth paragraph matches unlimited intake contract (FR #13604 / #13615)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEBHOOKS = ROOT / "jeeves" / "docs" / "webhooks.md"


def _auth_paragraph(doc: str) -> str:
    for line in doc.splitlines():
        if line.startswith("Auth:"):
            return line
    raise AssertionError("missing Auth paragraph in webhooks.md")


def test_fr13618_auth_says_intake_is_not_rate_limited():
    doc = WEBHOOKS.read_text(encoding="utf-8")
    auth = _auth_paragraph(doc)
    lower = auth.lower()
    assert "post /bob/v1/intake" in lower
    assert "not rate limited" in lower
    assert "never returns **429**" in auth or "never returns 429" in lower
    assert "their own rate limits" not in auth
    gitjobs = doc.split("### Intake (gitjobs)", 1)
    assert len(gitjobs) == 2
    assert "is not rate limited" in gitjobs[1].lower()


def test_fr13618_intake_errors_still_no_429():
    doc = WEBHOOKS.read_text(encoding="utf-8")
    section = doc.split("## Intake errors", 1)[1].split("##", 1)[0]
    assert "429" not in section