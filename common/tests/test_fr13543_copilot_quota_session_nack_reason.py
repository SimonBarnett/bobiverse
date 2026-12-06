"""FR #13543: Copilot seat NACK uses reason=copilot-exhausted on session quota fail."""
from __future__ import annotations

import json
from pathlib import Path

import bob_copilot as bc
import ear_copilot_seat as ecs
import ear_copilot_workers as ecw


MACHINE = "marchhare"
NICK = f"{MACHINE}-copilot1"
REPO = "SimonBarnett/bobiverse"
MODEL = "Copilot-MRB"
ASSIGN = (
    f"{NICK}: MRB {REPO}#12377 https://github.com/{REPO}/pull/12377 "
    "MRB for cloud product skill path"
)


def _install(tmp_path: Path) -> tuple[Path, Path]:
    install = tmp_path / "install"
    home = tmp_path / "home"
    install.mkdir(parents=True)
    home.mkdir(parents=True)
    bc.store_copilot_count(install, 1, home=home)
    (home / "copilot-allowance.json").write_text(
        json.dumps({"remaining": 10, "state": "ok", "unlimited": False}) + "\n",
        encoding="utf-8",
    )
    return install, home


def test_session_monthly_quota_nacks_copilot_exhausted_not_vendor_message(tmp_path):
    install, home = _install(tmp_path)
    import ear_cloud_workers as ecw_cloud

    parsed = ecw_cloud.parse_assign(ASSIGN, NICK)
    assert parsed is not None
    sent: list[str] = []

    def ok_post(_path, _body):
        return {"id": "task-13543", "status": 201}

    def quota_fail(_path):
        return {
            "state": "failed",
            "sessions": [
                {
                    "error": {
                        "message": "You have exceeded your monthly quota",
                        "usage": {"type": "ai_credits"},
                    }
                }
            ],
        }

    out = ecs.dispatch_copilot_job(
        parsed,
        nick=NICK,
        model=MODEL,
        shop=f"#{MACHINE}",
        install_root=install,
        home=home,
        post=ok_post,
        get=quota_fail,
        sleep=lambda _s: None,
        send=sent.append,
        log=lambda _l: None,
    )
    assert out["status"] == "failed"
    nacks = [line for line in sent if line.startswith("NACK ")]
    assert len(nacks) == 1
    assert "reason=copilot-exhausted" in nacks[0]
    assert "monthly quota" not in nacks[0]
    blob = ecs.seat_outbox_path(install, NICK).read_text(encoding="utf-8")
    assert "reason=copilot-exhausted" in blob