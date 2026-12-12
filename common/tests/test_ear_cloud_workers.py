"""Ear-owned Cursor cloud shop clients (issue #10522)."""
from __future__ import annotations

import json
import subprocess
import urllib.error
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import ear_cloud_workers as ecw


def test_nicks_and_helo_fields():
    assert ecw.cloud_nicks("MarchHare") == ("marchhare-cursor1", "marchhare-cursor2")
    line = ecw.helo_line("composer-2", "marchhare-cloud1", "1.2.3")
    assert line == "HELO model=composer-2 nick=marchhare-cloud1 build=1.2.3"


def test_assign_accepts_only_fr_mrb_fix():
    nick = "marchhare-cloud1"
    fr = ecw.parse_assign("marchhare-cloud1: FR SimonBarnett/bobiverse#10522 https://github.com/x", nick)
    assert fr is not None and ecw.decide_assign(fr) == "ack"
    assert ecw.ack_line(fr["task"], fr["repo"], fr["num"]) == "ACK FR SimonBarnett/bobiverse#10522"
    uat = ecw.parse_assign("marchhare-cloud1: UAT SimonBarnett/bobiverse#9 https://github.com/x", nick)
    assert uat is not None and ecw.decide_assign(uat) == "nack"
    other = ecw.parse_assign("marchhare-cloud2: FR SimonBarnett/bobiverse#1 http://x", nick)
    assert other is None


def test_log_line_drops_secrets():
    line = ecw.log_line("resolve", "marchhare-cloud1", model="composer-2", token="sekret")
    assert "model=composer-2" in line
    assert "sekret" not in line
    assert "token=" not in line
    leaked = ecw.log_line("ACK", "marchhare-cloud1", job="o/r#1", note="password=hunter2")
    assert "hunter2" not in leaked
    assert "redacted" in leaked


def test_empty_model_does_not_start_and_never_launches_worker(monkeypatch):
    monkeypatch.setattr(
        ecw,
        "resolve_bob_ear_start",
        lambda env=None: ("", {}, None, "no_model"),
    )
    lines: list[str] = []
    ecw.run_pair(
        host="127.0.0.1",
        port=1,
        machine="marchhare",
        shop="#marchhare",
        install_root=".",
        env={},
        log=lines.append,
    )
    assert len(lines) == 2
    assert all("step=resolve" in line and "reason=no_model" in line for line in lines)
    assert ecw.starts_bob_worker() is False


def test_session_launch_script_drops_api_key(tmp_path):
    script = ecw.session_launch_script(
        r"C:\agent.cmd",
        ["-p", "hello"],
        tmp_path / "agent.log",
        tmp_path / "exit.txt",
    )
    assert "GIT_TERMINAL_PROMPT" in script
    assert "Remove-Item Env:CURSOR_API_KEY" in script
    assert "Remove-Item Env:CURSOR_API_ENDPOINT" in script
    assert "if ($null -eq $code) { $code = 1 }" in script
    assert "sekret" not in script


def test_fr10595_outbox_ack_and_agent_log(tmp_path):
    box = tmp_path / "outbox.txt"
    repo = "SimonBarnett/bobiverse"
    assert not ecw.outbox_has_ack(box, "MRB", repo, "10574")
    ecw.append_seat_outbox(box, "#marchhare", "ACK MRB SimonBarnett/bobiverse#10574")
    assert ecw.outbox_has_ack(box, "MRB", repo, "10574")
    log_path = ecw.seat_agent_log(tmp_path / "marchhare-cloud2")
    ecw.append_agent_log(log_path, "cloud: status RUNNING")
    assert "RUNNING" in log_path.read_text(encoding="utf-8")
    assert ecw.AGENT_STALL_S >= 600


def test_agent_error_posts_intake(tmp_path, monkeypatch):
    sent = {}

    class _Resp:
        status = 202
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False

    def _open(request, timeout=0):
        sent["url"] = request.full_url
        sent["body"] = request.data.decode()
        sent["ua"] = request.get_header("User-agent")
        return _Resp()

    lines = []
    ecw.report_agent_error(
        nick="marchhare-cloud1",
        job="SimonBarnett/bobiverse#1",
        reason="GIVEUP",
        detail="reason=gh_auth_missing",
        install_root=tmp_path,
        log=lines.append,
        opener=_open,
    )
    assert sent["url"].endswith("/bob/v1/intake")
    assert sent["ua"] == "bob-ear-intake"
    doc = json.loads(sent["body"])
    assert doc["repo"] == "SimonBarnett/bobiverse"
    assert doc["dedupe_key"] == "cloud-agent:marchhare:gh_auth_missing"
    assert doc["idempotency_key"] == (
        "cloud-agent:marchhare-cloud1:SimonBarnett/bobiverse#1:gh_auth_missing"
    )
    assert "gh_auth_missing" in sent["body"]
    assert any("step=intake" in line for line in lines)
    ecw.append_agent_log(tmp_path / "agent.log", "password=hunter2")
    assert "hunter2" not in (tmp_path / "agent.log").read_text(encoding="utf-8")


def test_queued_intake_posts_until_accepted(tmp_path, monkeypatch):
    queued = tmp_path / "home" / "report-outbox"
    queued.mkdir(parents=True)
    payload = {"kind": "issue", "repo": "SimonBarnett/bobiverse", "title": "cloud seat", "idempotency_key": "k"}
    (queued / "report-cloud-seat-TypeError.json").write_text(json.dumps(payload), encoding="utf-8")
    import bob_home
    monkeypatch.setattr(bob_home, "report_outbox_dirs", lambda **kwargs: [queued])
    calls = {"n": 0}

    class _Resp:
        status = 202
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False

    def _open(request, timeout=0):
        calls["n"] += 1
        if calls["n"] == 1:
            raise urllib.error.HTTPError(request.full_url, 503, "down", hdrs=None, fp=None)
        return _Resp()

    lines = []
    assert ecw.flush_queued_intake(tmp_path, lines.append, opener=_open) == 0
    assert (queued / "report-cloud-seat-TypeError.json").is_file()
    assert any("http_status=503" in line for line in lines)
    assert ecw.flush_queued_intake(tmp_path, lines.append, opener=_open) == 1
    assert not (queued / "report-cloud-seat-TypeError.json").exists()


def test_agent_cmd_argv_skips_cloud_api(tmp_path, monkeypatch):
    fixture = tmp_path / "models.json"
    fixture.write_text(
        json.dumps(
            {
                "agents": [
                    {
                        "agent": "Bob",
                        "cli": "Grok Build",
                        "model": "composer-2.5",
                        "mcps": {"bob-mcp": True},
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("BOB_MODELS_FIXTURE", str(fixture))
    fake_grok = tmp_path / "agent.exe"
    fake_grok.write_bytes(b"stub")
    monkeypatch.setattr(ecw, "_resolve_grok_agent_exe", lambda env=None: fake_grok)
    agent_cmd = tmp_path / "cursor-agent.cmd"
    agent_cmd.write_text("@echo off\r\n", encoding="utf-8")
    monkeypatch.setattr(ecw, "resolve_agent_cmd", lambda env=None: (str(agent_cmd), ""))
    argv = ecw.cursor_worker_argv(
        str(agent_cmd),
        str(tmp_path),
        "marchhare-cloud1: FR SimonBarnett/bobiverse#1",
        tmp_path / "run",
    )
    assert argv[0] == "powershell.exe"
    script = (tmp_path / "run" / "launch-cursor.ps1").read_text(encoding="utf-8")
    assert "--trust --force --approve-mcps" in script
    assert "--workspace" in script or "--cwd" in script
    assert " -p " not in script and "--output-format" not in script and "--worktree-base" not in script
    mcp = json.loads((tmp_path / ".cursor" / "mcp.json").read_text(encoding="utf-8"))
    assert mcp["mcpServers"]["skill-dag"]["url"] == "https://bob-mcp.ntsa.uk/mcp"
    prompt = ecw.job_prompt("assign", "MRB", "SimonBarnett/bobiverse", "9", "#marchhare", r"C:\ai\bob\home\cloud-seats\marchhare-cloud1\outbox.txt")
    assert "list_catalog and get_skill" in prompt
    src = Path(ecw.__file__).read_text(encoding="utf-8")
    ack_at = src.find("ack_wire = ack_line")
    prompt_at = src.find("prompt = cloud_mef_job_prompt(")
    give_at = src.find("GIVEUP", prompt_at)
    assert ack_at != -1 and prompt_at > ack_at and give_at > prompt_at
    assert "do not GIVEUP skill-dag-mcp-down" in prompt
    assert "GIVEUP with reason skill-dag-mcp-down" not in prompt
    assert "DONE MRB SimonBarnett/bobiverse#9 PASS|FAIL" in prompt
    box = tmp_path / "outbox.txt"
    assert ecw.append_seat_outbox(box, "#marchhare", "ACK MRB SimonBarnett/bobiverse#9") == "ACK MRB SimonBarnett/bobiverse#9"
    assert box.read_text(encoding="utf-8") == "PRIVMSG #marchhare :ACK MRB SimonBarnett/bobiverse#9\n"
    assert "home\\outbox.txt" not in prompt or "Never write the ear home outbox" in prompt
    assert ecw.is_terminal_payload("DONE MRB SimonBarnett/bobiverse#9 PASS https://github.com/o/r/pull/1")
    assert not ecw.is_terminal_payload("ACK MRB SimonBarnett/bobiverse#9")
    assert ecw.outbox_payload("PRIVMSG #marchhare :ACK MRB SimonBarnett/bobiverse#9") == "ACK MRB SimonBarnett/bobiverse#9"
    token_home = tmp_path / "ghhome"
    token_file = token_home / ".grok" / "bob" / "github.token"
    token_file.parent.mkdir(parents=True)
    token_file.write_text("ghp_test_token_value\n", encoding="utf-8")
    monkey_env = {"PATH": "x", "USERPROFILE": str(token_home), "GH_TOKEN": "", "GITHUB_TOKEN": ""}
    seated = ecw.agent_child_env(str(token_home), monkey_env)
    assert ecw.apply_seat_gh(seated) in ("file", "env")
    assert seated["GH_TOKEN"] == "ghp_test_token_value"
    assert "gh auth git-credential" in seated["GIT_CONFIG_VALUE_0"]
    empty = ecw.agent_child_env(str(tmp_path / "empty-home"), {"PATH": "x", "GH_TOKEN": "", "GITHUB_TOKEN": ""})
    assert ecw.apply_seat_gh(empty, paths=[tmp_path / "missing-token"]) == "none"


def test_bind_cursor_cloud_api_key_replaces_direct_session(tmp_path):
    install = tmp_path / "bob"
    key_file = install / "config" / "cursor.api.key"
    key_file.parent.mkdir(parents=True)
    key_file.write_text("file-key-value\n", encoding="utf-8")
    env = {"CURSOR_API_KEY": "inherited-key", "CURSOR_API_ENDPOINT": "https://example.invalid", "PATH": "x"}
    assert ecw.bind_cursor_cloud_api_key(env, install) == "api-key"
    assert env["CURSOR_API_KEY"] == "file-key-value"
    assert "CURSOR_API_ENDPOINT" not in env
    assert ecw.cursor_session_label(env) == "api-key"
    missing = {"CURSOR_API_KEY": "inherited-key", "PATH": "x"}
    assert ecw.bind_cursor_cloud_api_key(missing, tmp_path / "no-install") == ""
    assert "CURSOR_API_KEY" not in missing
    assert ecw.cursor_session_label(missing) == (ecw.interactive_user() or "direct")


def test_apply_seat_gh_install_config_and_bob_config_dir(tmp_path):
    install = tmp_path / "bob"
    tok = install / "config" / "github.token"
    tok.parent.mkdir(parents=True)
    tok.write_text("ghp_install_root_only\n", encoding="utf-8")
    profile = tmp_path / "profile"
    profile.mkdir()
    env = ecw.agent_child_env(
        str(profile),
        {"PATH": "x", "USERPROFILE": str(profile), "GH_TOKEN": "", "GITHUB_TOKEN": ""},
    )
    ecw.prime_cloud_seat_config(env, install)
    assert env["BOB_CONFIG_DIR"] == str(install / "config")
    assert ecw.apply_seat_gh(env, install_root=install) == "file"
    assert env["GH_TOKEN"] == "ghp_install_root_only"


def test_seat_github_token_paths_dedupes(tmp_path, monkeypatch):
    import gh_filer

    install = tmp_path / "install"
    inst_tok = install / "config" / "github.token"
    inst_tok.parent.mkdir(parents=True)
    inst_tok.write_text("x", encoding="utf-8")
    extra = tmp_path / "jeeves" / "config" / "github.token"
    extra.parent.mkdir(parents=True)
    extra.write_text("y", encoding="utf-8")

    def _paths():
        return [inst_tok, extra]

    monkeypatch.setattr(gh_filer, "_token_candidate_paths", _paths)
    paths = ecw.seat_github_token_paths({}, install)
    assert paths[0] == inst_tok
    assert paths.count(inst_tok) == 1


def test_agent_cmd_argv_skips_cloud_api_cursor_tail(tmp_path, monkeypatch):
    class _Refuse:
        kind = "refuse"
        reason = "explicit cursor: MarchHare tokens exhausted (si@ntsa.uk remaining=0)"

    class _Ok:
        kind = "cursor"
        reason = "explicit cursor (account=si@ntsa.uk remaining=unknown)"

    import bob_worker
    monkeypatch.setattr(bob_worker, "explicit_cursor_si_decision", lambda *a, **k: _Refuse())
    assert "remaining=0" in ecw.cursor_tokens_message("agent.cmd", tmp_path)
    monkeypatch.setattr(bob_worker, "explicit_cursor_si_decision", lambda *a, **k: _Ok())
    assert ecw.cursor_tokens_message("agent.cmd", tmp_path) == ""
    env = ecw.agent_child_env(r"C:\Users\Administrator", {"CURSOR_API_KEY": "sekret", "PATH": "x"})
    assert env["CURSOR_API_KEY"] == "sekret"
    assert env["GIT_TERMINAL_PROMPT"] == "0"
    assert env["USERPROFILE"].endswith("Administrator")
    assert ecw.pr_url_from_text("opened https://github.com/SimonBarnett/bobiverse/pull/9") .endswith("/pull/9")


def test_fr10600_cloud_seat_skill_catalog_mcp(tmp_path, monkeypatch):
    """FR #10600: write_skill_dag_mcp and job_prompt use bob.ntsa.uk; no skill-book git clone."""
    fixture = tmp_path / "models.json"
    fixture.write_text(
        json.dumps(
            {
                "agents": [
                    {
                        "agent": "Bob",
                        "cli": "Grok Build",
                        "model": "composer-2.5",
                        "mcps": {"bob-mcp": True},
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("BOB_MODELS_FIXTURE", str(fixture))
    mcp_file = ecw.write_skill_dag_mcp(str(tmp_path / "ws"), str(tmp_path / "home"))
    assert mcp_file is not None
    doc = json.loads(mcp_file.read_text(encoding="utf-8"))
    assert doc["mcpServers"]["skill-dag"] == {"url": "https://bob-mcp.ntsa.uk/mcp"}
    prompt = ecw.job_prompt(
        "marchhare-cloud1: FR SimonBarnett/bobiverse#10600",
        "FR",
        "SimonBarnett/bobiverse",
        "10600",
        "#marchhare",
        r"C:\ai\bob\home\cloud-seats\marchhare-cloud1\outbox.txt",
        "marchhare-cloud1",
    )
    assert "skill-dag at https://bob-mcp.ntsa.uk/mcp" in prompt
    assert "Do not git clone a skill book" in prompt


def test_launch_payload_requires_dag_mcp(tmp_path, monkeypatch):
    fixture = tmp_path / "models.json"
    fixture.write_text(
        json.dumps(
            {
                "agents": [
                    {
                        "agent": "Bob",
                        "cli": "Grok Build",
                        "model": "composer-2.5",
                        "mcps": {"bob-mcp": True},
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("BOB_MODELS_FIXTURE", str(fixture))
    body = ecw.launch_payload("composer-2", "SimonBarnett/bobiverse", "marchhare-cloud1: FR SimonBarnett/bobiverse#1")
    servers = body["mcpServers"]
    assert servers == [{"name": "skill-dag", "url": "https://bob-mcp.ntsa.uk/mcp"}]
    assert "https://bob-mcp.ntsa.uk/mcp" in body["prompt"]["text"]
    assert "git clone" not in body["prompt"]["text"] or "Do not git clone" in ecw.job_prompt("a", "FR", "o/r", "1")
    cfg = ecw.write_skill_dag_mcp(str(tmp_path), str(tmp_path / "home"))
    written = json.loads(cfg.read_text(encoding="utf-8"))
    assert written["mcpServers"]["skill-dag"]["url"] == "https://bob-mcp.ntsa.uk/mcp"
    assert body["model"] == {"id": "composer-2"}


def test_nak_busy_after_finish_is_the_same_job():
    closed = {
        "task": "FR",
        "repo": "SimonBarnett/bobiverse",
        "num": "10601",
        "line": "DONE FR SimonBarnett/bobiverse#10601 https://github.com/SimonBarnett/bobiverse/pull/10653",
    }
    nak = ecw.parse_busy_accepted(
        "marchhare-cloud1: NAK !BORED busy (accepted FR SimonBarnett/bobiverse#10601)",
        "marchhare-cloud1",
    )
    assert ecw.same_closed_job(closed, nak)
    other = ecw.parse_busy_accepted(
        "marchhare-cloud1: NAK !BORED busy (accepted FR SimonBarnett/bobiverse#10699)",
        "marchhare-cloud1",
    )
    assert not ecw.same_closed_job(closed, other)
    assert not ecw.same_closed_job(None, nak)


def test_fr10682_redispatch_after_done_is_same_job_not_new_ack():
    """FR #10682: assign replay after DONE|GIVEUP must not start another ACK turn."""
    closed = {
        "task": "MRB",
        "repo": "SimonBarnett/bobiverse",
        "num": "10566",
        "line": "GIVEUP MRB SimonBarnett/bobiverse#10566 reason=exit_1",
    }
    assign = ecw.parse_assign(
        "redqueen-cloud1: MRB SimonBarnett/bobiverse#10566 "
        "https://github.com/SimonBarnett/bobiverse/pull/10566",
        "redqueen-cloud1",
    )
    assert assign is not None
    assert ecw.same_closed_job(closed, assign)
    done_closed = {
        "task": "FR",
        "repo": "SimonBarnett/bobiverse",
        "num": "10601",
        "line": "DONE FR SimonBarnett/bobiverse#10601 https://github.com/SimonBarnett/bobiverse/pull/10911",
    }
    fresh = ecw.parse_assign(
        "marchhare-cloud1: FR SimonBarnett/bobiverse#10699 "
        "https://github.com/SimonBarnett/bobiverse/issues/10699",
        "marchhare-cloud1",
    )
    assert not ecw.same_closed_job(done_closed, fresh)
    src = Path(ecw.__file__).read_text(encoding="utf-8")
    assert "offer = parsed or restart" in src
    assert "same_closed_job(closed, offer)" in src
    assert "reason=not-run" in src
    assert "def publish_seat_closed(" in src
    assert "publish_shop_seat(nick)" in src
    assert "publish_seat_closed(nick)" in src
    assert 'nack_line(offer["task"], offer["repo"], offer["num"]) + " reason=not-run"' in src
    assert '"nack-skip"' in src
    assert 'f"PRIVMSG {shop} :reason=not-run"' not in src


def test_busy_accepted_nak_is_a_restart():
    line = "marchhare-cloud1: NAK !BORED busy (accepted MRB SimonBarnett/bobiverse#10618)"
    parsed = ecw.parse_busy_accepted(line, "marchhare-cloud1")
    assert parsed["task"] == "MRB"
    assert parsed["num"] == "10618"
    assert parsed["restart"].startswith("marchhare-cloud1: MRB SimonBarnett/bobiverse#10618 https://")
    assert ecw.parse_busy_accepted(line, "marchhare-cloud2") is None


def test_seat_finish_is_done_or_giveup():
    said = ["review done", "DONE MRB SimonBarnett/bobiverse#9 FAIL https://github.com/SimonBarnett/bobiverse/pull/9"]
    assert ecw.seat_finish_line(said, "MRB", "SimonBarnett/bobiverse", "9").startswith("DONE MRB")
    assert ecw.seat_finish_line(["no finish line"], "MRB", "SimonBarnett/bobiverse", "9") == "GIVEUP MRB SimonBarnett/bobiverse#9"
    prompt = ecw.job_prompt("a", "MRB", "SimonBarnett/bobiverse", "9")
    assert "unfinished until that DONE or GIVEUP" in prompt


def test_terminal_done_needs_pull_url():
    assert ecw.terminal_verb("FINISHED", "") == "nack"
    assert ecw.terminal_verb("FINISHED", "https://github.com/o/r/pull/3") == "done"
    assert ecw.terminal_verb("RUNNING", "") is None
    doc = {"status": "FINISHED", "target": {"prUrl": "https://github.com/o/r/pull/9"}}
    assert ecw.pr_url_from_agent(doc).endswith("/pull/9")


def test_mid_line_outbox_offset_resends_whole_ack(tmp_path):
    repo = "SimonBarnett/bobiverse"
    box = tmp_path / "outbox.txt"
    line = f"PRIVMSG #marchhare :ACK MRB {repo}#10699\n"
    done = f"PRIVMSG #marchhare :DONE MRB {repo}#10699 PASS https://github.com/{repo}/pull/10699\n"
    box.write_bytes(line.encode("utf-8") + done.encode("utf-8"))
    cut = line.encode("utf-8").find(b"monBarnett")
    fresh, _off = ecw.read_new_outbox(box, cut)
    payloads = [ecw.outbox_payload(item) for item in fresh]
    assert payloads[0] == f"ACK MRB {repo}#10699"
    assert payloads[1].startswith("DONE MRB")
    assert not any(item.startswith("monBarnett") for item in payloads)


def test_repeated_offer_or_nudge_asks_for_the_same_ack():
    nick = "marchhare-cloud1"
    repo = "SimonBarnett/bobiverse"
    offer = f":Jeeves!j@h PRIVMSG #marchhare :{nick}: MRB {repo}#10699 https://github.com/{repo}/pull/10699"
    nudge = f":Jeeves!j@h PRIVMSG #marchhare :nudge: {nick} quiet 401s with 20 offerable - ask !bored"
    assert ecw.chair_wants_ack(offer, nick, "MRB", repo, "10699")
    assert ecw.chair_wants_ack(nudge, nick, "MRB", repo, "10699")
    assert not ecw.chair_wants_ack(offer, nick, "MRB", repo, "10696")
    assert not ecw.chair_wants_ack(
        ":Jeeves!j@h PRIVMSG #marchhare :nudge: marchhare-cloud2 quiet 10s",
        nick, "MRB", repo, "10699",
    )


def test_fr11026_chair_nudge_asks_bored_matches_heal_wire():
    nick = "redqueen-cloud1"
    heal = (
        f":Jeeves!j@h PRIVMSG #redqueen :nudge: {nick} "
        "bored-latency lag_s=398 ask !bored"
    )
    quiet = (
        f":Jeeves!j@h PRIVMSG #redqueen :nudge: {nick} "
        "quiet 120s with 3 offerable - ask !bored"
    )
    assert ecw.chair_nudge_asks_bored(heal, nick)
    assert ecw.chair_nudge_asks_bored(quiet, nick)
    assert not ecw.chair_nudge_asks_bored(
        ":Jeeves!j@h PRIVMSG #redqueen :nudge: redqueen-cloud2 ask !bored", nick
    )
    assert not ecw.chair_nudge_asks_bored(
        f":Jeeves!j@h PRIVMSG #redqueen :nudge: {nick} recycling seat", nick
    )


def test_fr11026_idle_recv_loop_honors_shop_bored_nudge():
    src = Path(ecw.__file__).read_text(encoding="utf-8")
    assert "chair_nudge_asks_bored" in src
    assert 'log_line("nudge-bored"' in src
    assert "_say_bored(force=force)" in src


def test_exit_flush_reads_done_without_newline(tmp_path):
    """Agent wrote DONE and exited before a newline. Do not invent agent_exit."""
    repo = "SimonBarnett/bobiverse"
    box = tmp_path / "outbox.txt"
    line = f"DONE MRB {repo}#10752 PASS https://github.com/SimonBarnett/bobiverse/pull/10752"
    box.write_bytes(line.encode("utf-8"))
    waiting, held = ecw.read_new_outbox(box, 0)
    assert waiting == []
    assert held == 0
    flushed, off = ecw.read_new_outbox(box, 0, flush=True)
    assert off == len(line.encode("utf-8"))
    payload = ecw.outbox_payload(flushed[0])
    assert ecw.job_terminal(payload, "MRB", repo, "10752").startswith("DONE MRB")
    src = Path(ecw.__file__).read_text(encoding="utf-8")
    assert "read_new_outbox(outbox, out_off, flush=True)" in src


def test_printed_done_counts_and_outbox_lines_stay_split(tmp_path):
    repo = "SimonBarnett/bobiverse"
    said = f"**IRC closeout:** DONE FR {repo}#10591 https://github.com/SimonBarnett/bobiverse/pull/10641"
    assert ecw.seat_finish_line([said], "FR", repo, "10591").startswith("DONE FR")
    box = tmp_path / "outbox.txt"
    box.write_text(f"PRIVMSG #marchhare :DONE MRB {repo}#10635 PASS", encoding="utf-8")
    ecw.append_seat_outbox(box, "#marchhare", f"ACK FR {repo}#10591")
    text = box.read_text(encoding="utf-8")
    assert "PASS\nPRIVMSG" in text
    assert not text.endswith("PASSPRIVMSG")


def test_other_nicks_job_does_not_finish_this_seat():
    repo = "SimonBarnett/bobiverse"
    assert ecw.job_terminal(f"DONE FR {repo}#10581 https://github.com/SimonBarnett/bobiverse/pull/10635", "MRB", repo, "10633") == ""
    match = ecw.job_terminal(f"DONE MRB {repo}#10633 PASS https://github.com/SimonBarnett/bobiverse/pull/10633", "MRB", repo, "10633")
    assert match.startswith("DONE MRB")
    glued = "ACK MRB SimonBarnett/bobiverse#10633PRIVMSG #marchhare :DONE MRB SimonBarnett/bobiverse#10633 PASS https://github.com/SimonBarnett/bobiverse/pull/10633"
    parts = ecw.explode_glued_shop(glued)
    assert len(parts) == 2
    assert ecw.outbox_payload(parts[1]).startswith("DONE MRB")
    prompt = ecw.job_prompt("assign", "MRB", repo, "10633", shop="#marchhare", nick="marchhare-cloud1")
    assert "marchhare-cloud1" in prompt
    assert "only job is MRB" in prompt


def test_stdout_decode_is_not_a_fake_giveup_reason():
    src = Path(ecw.__file__).read_text(encoding="utf-8")
    assert 'encoding="utf-8"' in src
    assert "no_outbox_terminal" not in src
    assert ecw.seat_finish_line(["still working"], "MRB", "SimonBarnett/bobiverse", "9") == (
        "GIVEUP MRB SimonBarnett/bobiverse#9"
    )


def test_bored_once_a_minute_and_never_while_working():
    assert ecw.bored_due(False, 0, 100) is True
    assert ecw.bored_due(True, 0, 100) is False
    assert ecw.bored_due(False, 100, 159) is False
    assert ecw.bored_due(False, 100, 160) is True
    # Chair pushes on DONE. !bored inside the quiet window is NAK busy (offered).
    assert ecw.bored_due(False, 0, 100, released_at=90) is False
    assert ecw.bored_due(False, 0, 100, released_at=70) is True


def test_fr10547_http_error_logs_status_not_body():
    err = urllib.error.HTTPError(
        "https://api.cursor.com/v1/agents",
        403,
        "Forbidden",
        hdrs=None,
        fp=None,
    )
    assert ecw.exception_log_fields(err) == {"reason": "HTTPError", "http_status": 403}
    line = ecw.log_line("cloud-agent-failure", "marchhare-cloud1", **ecw.exception_log_fields(err))
    assert "http_status=403" in line
    assert "Forbidden" not in line
    assert "Bearer" not in line
    assert ecw.exception_log_fields(RuntimeError("boom")) == {"reason": "RuntimeError"}


def test_cloud_nick_any_number_is_a_shop_seat():
    import bobreport
    import gitclaim

    assert bobreport.parse_cloud_seat_nick("MarchHare-cloud12") == ("marchhare", "cloud12")
    assert bobreport.parse_cloud_seat_nick("marchhare-cloud") is None
    assert bobreport.is_shop_starve_nick("marchhare-cloud1") is True
    assert bobreport.is_shop_starve_nick("marchhare-41928") is True
    assert bobreport.is_shop_starve_nick("w-mh-1") is False
    assert bobreport.parse_cloud_seat_nick("bob-marchhare") is None
    assert gitclaim.canonical_worker_nick("marchhare-cloud3") == "marchhare-cloud3"
    assert gitclaim.seat_agent_kind(__import__("pathlib").Path("."), "marchhare-cloud1") == "cursor"
    assert gitclaim.worker_shop_channel("marchhare-cloud3") == "#marchhare"


def test_register_sends_server_pass_unlogged():
    lines = ecw.register_lines("marchhare-cloud1", "s3cret")
    assert lines[0] == "PASS s3cret"
    assert lines[1].startswith("NICK ")
    logged = ecw.log_line("connect", "marchhare-cloud1", model="composer-2.5")
    assert "s3cret" not in logged


def test_throttle_retry_is_two_minutes():
    assert ecw.retry_delay_s("ERROR :You have attempted to connect too many times") == 120.0
    assert ecw.retry_delay_s("irc closed") == 20.0
    assert "password" not in ecw.safe_irc_reason("ERROR password=hunter2")


def test_read_build(tmp_path):
    (tmp_path / "VERSION").write_text("9.9.9\n", encoding="utf-8")
    assert ecw.read_build(tmp_path) == "9.9.9"
    assert ecw.read_build(tmp_path / "missing") == "unknown"


def test_stream_feedback_is_shop_text_without_secrets():
    lines = ecw.feedback_texts("status", '{"status":"RUNNING"}')
    assert lines == ["cloud: status RUNNING"]
    lines = ecw.feedback_texts("tool_call", '{"name":"shell","status":"started","args":{"token":"sekret"}}')
    assert lines == ["cloud: tool shell started"]
    assert "sekret" not in " ".join(lines)
    lines = ecw.feedback_texts("assistant", '{"text":"password=hunter2"}')
    assert lines == ["cloud: redacted"]
    assert ecw.feedback_texts("heartbeat", "{}") == []


def test_fr10573_seat_target_zero_suppresses_cloud(tmp_path, monkeypatch):
    monkeypatch.setattr(ecw, "resolve_bob_cloud_disabled", lambda *a, **k: (False, ""))
    bridge = tmp_path / "bridge"
    bridge.mkdir()
    (bridge / "config.json").write_text(json.dumps({"seat_target": 0}), encoding="utf-8")
    env = {"BOB_BRIDGE_HOME": str(bridge)}
    assert ecw.read_bridge_seat_target(env) == 0
    assert ecw.cloud_seats_suppressed(tmp_path, env) == "seat_target=0"


def test_fr10670_empty_online_alone_does_not_suppress_cloud_without_bridge_pin(tmp_path, monkeypatch):
    monkeypatch.setattr(ecw, "resolve_bob_cloud_disabled", lambda *a, **k: (False, ""))
    monkeypatch.setattr(ecw, "_bridge_candidates", lambda env=None: [])
    flag = tmp_path / "run" / "startworker"
    flag.mkdir(parents=True)
    (flag / "empty-online.disabled").write_text("operator\n", encoding="utf-8")
    assert ecw.empty_online_disabled(tmp_path) is True
    assert ecw.cloud_seats_suppressed(tmp_path, {}) == ""


def test_start_agent_process_is_headless_popen(monkeypatch, tmp_path):
    seen: list[dict] = []

    def _popen(*_args, **kwargs):
        seen.append(dict(kwargs))
        return mock.MagicMock(stdout=iter(()), poll=mock.Mock(return_value=0))

    monkeypatch.setattr(ecw.subprocess, "Popen", _popen)
    monkeypatch.setattr(ecw, "interactive_user", lambda: "Administrator")
    proc = ecw.start_agent_process(
        [r"C:\agent.cmd", "run"],
        cwd=str(tmp_path),
        env={
            "USERPROFILE": r"C:\Users\Administrator",
            "CURSOR_API_KEY": "seat-key",
        },
        seat_dir=tmp_path / "seat",
    )
    assert len(seen) == 1
    assert seen[0]["stdin"] is subprocess.DEVNULL
    assert seen[0]["creationflags"] == getattr(subprocess, "CREATE_NO_WINDOW", 0)
    assert not isinstance(proc, ecw.SessionAgent)


def test_fr10573_start_from_ear_logs_suppressed_not_run_pair(tmp_path, monkeypatch):
    monkeypatch.setattr(ecw, "resolve_bob_cloud_disabled", lambda *a, **k: (False, ""))
    bridge = tmp_path / "bridge"
    bridge.mkdir()
    (bridge / "config.json").write_text(json.dumps({"seat_target": 0}), encoding="utf-8")
    lines: list[str] = []
    called = {"pair": 0}

    def _pair(**_kwargs):
        called["pair"] += 1

    monkeypatch.setattr(ecw, "run_pair", _pair)
    ear = mock.MagicMock()
    ear._cloud_workers_started = False
    ear.args = SimpleNamespace(nick="bob-flamingo", host="127.0.0.1", port=6697, password="")
    ear.original_nick = "bob-flamingo"
    ear._shop_channel.return_value = "#flamingo"
    ear._install_root.return_value = tmp_path

    import irc_agent

    logged: list[str] = []
    with mock.patch.object(irc_agent, "info", side_effect=lambda m: logged.append(m)):
        with mock.patch.dict(
            "os.environ",
            {"BOB_BRIDGE_HOME": str(bridge), "BOB_CLOUD_DISABLED": ""},
            clear=False,
        ):
            ecw.start_from_ear(ear)
    assert called["pair"] == 0
    assert ear._cloud_workers_started is True
    assert any("suppressed" in line and "seat_target=0" in line for line in logged)
    assert any("source=" in line for line in logged)
    assert any("flamingo-cursor1" in line for line in logged)
    assert any("flamingo-cursor2" in line for line in logged)


def test_api_key_from_env_or_file_never_logged(tmp_path):
    assert ecw.resolve_cursor_api_key({}, tmp_path) == ("", "none")
    got, src = ecw.resolve_cursor_api_key({"CURSOR_API_KEY": "sekret"}, tmp_path)
    assert got == "sekret" and src == "env:CURSOR_API_KEY"
    cfg = tmp_path / "config"
    cfg.mkdir()
    (cfg / "cursor.api.key").write_text("filekey\n", encoding="utf-8")
    got, src = ecw.resolve_cursor_api_key({}, tmp_path)
    assert got == "filekey" and src == "file:config/cursor.api.key"
    line = ecw.log_line("resolve", "marchhare-cloud1", credential=src)
    assert "filekey" not in line
    assert "credential=file:config/cursor.api.key" in line

def test_recover_mrb_verdict_board_shapes():
    repo = "SimonBarnett/bobiverse"
    void_board = (
        f"MRB {repo}#10827\n"
        "# MRB #10827 — **VOID** (not merged)\n"
        "Drift verdict: PASS\n"
        "closed as duplicate\n"
    )
    line = ecw.seat_finish_line([void_board], "MRB", repo, "10827")
    assert line.startswith("DONE MRB") and " FAIL " in line

    list_verdict = (
        f"## MRB: [PR #973](https://github.com/{repo}/pull/973) — **PASS**\n"
        f"- **Verdict:** PASS\n"
        f"hostile review **PASS**\n"
        f"{repo}#973\n"
    )
    assert ecw.seat_finish_line([list_verdict], "MRB", repo, "973").startswith(
        f"DONE MRB {repo}#973 PASS"
    )

    heading = f"### Drift: **PASS**\nFull hostile review **PASS**\n{repo}#979\n"
    assert ecw.seat_finish_line([heading], "MRB", repo, "979").startswith(
        f"DONE MRB {repo}#979 PASS"
    )


def test_recover_fr_closes_and_incomplete_no_pr():
    repo = "SimonBarnett/bobiverse"
    done_fr = (
        f"Implemented FR #{9130}\n"
        f"### PR\n"
        f"Closes {repo}#9130\n"
        f"https://github.com/{repo}/pull/10900\n"
    )
    assert ecw.seat_finish_line([done_fr], "FR", repo, "9130") == (
        f"DONE FR {repo}#9130 https://github.com/{repo}/pull/10900"
    )


def test_fr13016_recover_markdown_done_fr_chat_line():
    """Flamingo cloud seat printed **DONE** `FR repo#N` without outbox (intake #13016)."""
    repo = "SimonBarnett/bobiverse"
    board = (
        "**PR:** https://github.com/SimonBarnett/bobiverse/pull/12841\n"
        "`closingIssuesReferences` includes **#12840**.\n"
        "**DONE** `FR SimonBarnett/bobiverse#12840` "
        "https://github.com/SimonBarnett/bobiverse/pull/12841\n"
    )
    assert ecw.seat_finish_line([board], "FR", repo, "12840") == (
        "DONE FR SimonBarnett/bobiverse#12840 "
        "https://github.com/SimonBarnett/bobiverse/pull/12841"
    )

    incomplete = (
        f"Work for {repo}#953 is ready locally.\n"
        "I can open a PR if you want.\n"
        "say if you want a PR\n"
    )
    assert ecw.seat_finish_line([incomplete], "FR", repo, "953") == (
        f"GIVEUP FR {repo}#953 reason=no_pr"
    )


def test_recover_fenced_text_done_and_slice_chunk():
    repo = "SimonBarnett/bobiverse"
    fenced = (
        "notes\n"
        "```text\n"
        f"DONE MRB {repo}#965 PASS https://github.com/{repo}/pull/965\n"
        "```\n"
    )
    assert ecw.seat_finish_line([fenced], "MRB", repo, "965").startswith(
        f"DONE MRB {repo}#965 PASS"
    )

    raw = (
        f"launch MRB {repo}#100\nold junk Verdict: FAIL\n"
        f"launch MRB {repo}#965\n"
        f"Verdict: PASS\n{repo}#965\n"
        f"launch FR {repo}#1\nlater\n"
    )
    chunk = ecw.slice_agent_launch_chunk(raw, "MRB", f"{repo}#965")
    assert "launch MRB" in chunk and "#965" in chunk
    assert "launch FR" not in chunk
    assert "old junk" not in chunk


def test_job_prompt_forbids_ask_to_open_pr():
    prompt = ecw.job_prompt("a", "FR", "SimonBarnett/bobiverse", "9")
    assert "Do not stop at" in prompt
    assert "Chat Verdict: PASS is not enough" in prompt


def test_bare_exit_reason_is_no_shop_done():
    src = Path(ecw.__file__).read_text(encoding="utf-8")
    assert "reason=no_shop_done" in src
    assert 'finish = f"{finish} reason=agent_exit"' not in src


def test_workspace_timeout_is_a_giveup_reason():
    err = subprocess.TimeoutExpired(["git", "worktree", "add"], 60)
    assert ecw.workspace_failure_reason(err, "") == "worktree_timeout"
    assert ecw.workspace_failure_reason(AttributeError("missing"), "") == "AttributeError"
    assert ecw.workspace_failure_reason(None, "") == "no_workspace"
    assert ecw.workspace_failure_reason(None, r"C:\ai\cloud-worktrees\seat") == ""
