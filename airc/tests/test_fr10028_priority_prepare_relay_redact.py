"""FR #10028: live HR Smith tabula prepare via relay — IRC reply redaction."""
from __future__ import annotations

import json

import airc_priority as ap
import airc_priority_cli as pcl


def _secret() -> str:
    return "FAKE_" + "TABULA_PW"


def test_fr10028_cli_prepare_errors_redacted_before_irc_frame():
    secret = _secret()
    body = {
        "ok": False,
        "runner": "cli",
        "errors": [f"auth rejected {secret}", "password=leak"],
        "action": "prepare",
    }
    red = pcl.redact_priority_payload(body, [secret])
    out, code = ap.format_bounded_priority_out("aabb10028", red, 1)
    assert code == 1
    assert secret not in out
    low = out.lower()
    assert '"password"' not in low or "redacted-unsafe-payload" in low


def test_fr10028_format_bounded_scrubs_password_equals_defense_in_depth():
    """format_bounded_priority_out scrubs password= even when caller omitted secrets list."""
    body = {
        "ok": False,
        "runner": "cli",
        "errors": ["failed: password=leak-on-wire"],
        "action": "prepare",
    }
    out, _ = ap.format_bounded_priority_out("dead10028", body, 1)
    assert "password=leak-on-wire" not in out
    assert "password=***" in out


def test_fr10028_priority_verb_result_reply_lines_no_secret():
    secret = _secret()
    payload = pcl.redact_priority_payload(
        {
            "ok": True,
            "runner": "cli",
            "action": "prepare",
            "reason": "prepared",
            "errors": [],
        },
        [secret],
    )
    res = ap.PriorityVerbResult(
        ok=True, exit_code=0, job_id="beef1002", payload=payload
    )
    lines = res.reply_lines()
    joined = "\n".join(lines)
    assert secret not in joined
    assert "DONE id=beef1002" in joined


def test_fr10028_fixture_ok_errors_shape_is_secret_free():
    from pathlib import Path

    from repo_layout import ROOT

    fx = (
        ROOT
        / "airc/docs/evidence/fr10028-hrsmith-tabula-prepare-relay/prepare-relay-response-shape.fixture.json"
    )
    blob = json.loads(fx.read_text(encoding="utf-8"))
    text = json.dumps(blob)
    assert "password=" not in text.lower()
    assert "FAKE_" not in text
    assert "ok" in blob
    assert isinstance(blob.get("errors"), list)