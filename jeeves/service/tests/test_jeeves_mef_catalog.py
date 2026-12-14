"""Host catalog: one fixture part, no compile-time command reference."""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOST = ROOT / "Jeeves.Host" / "Jeeves.Host.csproj"
FIXTURE = ROOT / "tests" / "FixturePart" / "FixturePart.csproj"


def run_host(*args: str) -> str:
    proc = subprocess.run(
        ["dotnet", "run", "--project", str(HOST), "-c", "Release", "--no-build", "--", "--self-check", *args],
        capture_output=True,
        text=True,
        check=False,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    return out


def test_host_csproj_has_no_command_reference():
    text = (ROOT / "Jeeves.Host" / "Jeeves.Host.csproj").read_text(encoding="utf-8")
    assert "service/commands" not in text.replace("\\", "/")
    assert "Jeeves.Engine" not in text
    assert "FixturePart" not in text


def test_runtime_loads_queue_engine_without_a_project_reference():
    engine = ROOT / "engines" / "queue" / "Jeeves.Engine.Queue.csproj"
    subprocess.check_call(["dotnet", "build", str(HOST), "-c", "Release", "-v", "q"])
    subprocess.check_call(["dotnet", "build", str(engine), "-c", "Release", "-v", "q"])
    built = next((ROOT / "engines" / "queue" / "bin").rglob("Jeeves.Engine.Queue.dll"))
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copy(built, Path(tmp) / built.name)
        out = run_host("runtime", tmp)
    assert "queue=live" in out
    assert "auth=stub" in out
    assert "resync=stub" in out


def test_catalog_fixture_calls_roster():
    subprocess.check_call(["dotnet", "build", str(HOST), "-c", "Release", "-v", "q"])
    subprocess.check_call(["dotnet", "build", str(FIXTURE), "-c", "Release", "-v", "q"])
    built = next((ROOT / "tests" / "FixturePart" / "bin").rglob("Jeeves.FixturePart.dll"))
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copy(built, Path(tmp) / "Jeeves.FixturePart.dll")
        out = run_host("catalog", tmp)
    assert "parts=1" in out
    assert "fixture-called" in out
    assert "roster:ok" in out


def test_reader_sample_1_stays_running():
    subprocess.check_call(["dotnet", "build", str(HOST), "-c", "Release", "-v", "q"])
    out = run_host("reader-1")
    assert "Running" in out
    assert "socket-open" in out
    assert "reconnects=0" in out
    src = (ROOT / "Jeeves.Host" / "IrcSession.cs").read_text(encoding="utf-8")
    assert "Environment.Exit" not in src
    assert "FailFast" not in src


def test_reader_sample_2_rejoins():
    out = run_host("reader-2")
    assert "Running" in out
    assert "joined" in out
    assert "reconnects=1" in out


def test_irc_plan_names_the_fleet_socket_without_opening_one():
    src = (ROOT / "Jeeves.Host" / "IrcLink.cs").read_text(encoding="utf-8")
    assert "ClientWebSocket" in src
    assert "wss://wsirc.ntsa.uk:443/" in src
    assert "Jeeves_" not in src
    assert "pass-rejected" in src
    assert "BOB_IRC_PASSWORD" in src
    assert "config\\nickserv.password" in src or "config/nickserv.password" in src
    subprocess.check_call(["dotnet", "build", str(HOST), "-c", "Release", "-v", "q"])
    out = run_host("irc-plan")
    assert "wss://wsirc.ntsa.uk:443/" in out
    assert "url-ok" in out
    assert "NICK Jeeves" in out
    assert "PONG :x" in out
    assert "nick-taken" in out
    assert "welcome" in out
    assert "#bobiverse,#walrus" in out
    assert "SAMODE #bobiverse +o Jeeves" in out
    assert "SAMODE #walrus +o Jeeves" in out


def test_self_op_skips_channel_already_held():
    subprocess.check_call(["dotnet", "build", str(HOST), "-c", "Release", "-v", "q"])
    out = run_host("self-op")
    assert "skip #bobiverse" in out
    assert "SAMODE #walrus +o Jeeves" in out
    assert "SAMODE #bobiverse +o Jeeves" not in out
    assert "SAMODE #flamingo +o Jeeves" not in out
    assert "again=0" in out
    oper = (ROOT / "Jeeves.Host" / "OperCred.cs").read_text(encoding="utf-8")
    assert "AIRC2" in oper
    assert "CryptUnprotectData" in oper


def test_help_reply_follows_where_it_was_asked():
    subprocess.check_call(["dotnet", "build", str(HOST), "-c", "Release", "-v", "q"])
    out = run_host("help-reply")
    assert "PRIVMSG #bobiverse :help - List commands or one command syntax." in out
    assert "PRIVMSG half :help - List commands or one command syntax." in out
    assert "PRIVMSG #bobiverse :denied (ops or halfops required)" in out
    assert "shop=0" in out
    assert "own=0" in out


def test_ping_replies_in_channel_and_private():
    subprocess.check_call(["dotnet", "build", str(HOST), "-c", "Release", "-v", "q"])
    out = run_host("ping-reply")
    assert "PRIVMSG #bobiverse :pong" in out
    assert "PRIVMSG op :pong" in out
    assert "PRIVMSG #bobiverse :denied (ops or halfops required)" in out
    assert "shop=0" in out


def test_bored_replies_in_the_shop_channel():
    subprocess.check_call(["dotnet", "build", str(HOST), "-c", "Release", "-v", "q"])
    out = run_host("bored-reply")
    assert "PRIVMSG #marchhare :marchhare-cursor1: nothing queued" in out
    assert "help-shop=0" in out
    assert "shop-done" in out
    assert "done-shop=0" in out
    assert "disk=MRB SimonBarnett/bobiverse#9" in out
    assert "noted" in out
    assert "after=FR SimonBarnett/bobiverse#2" in out
    assert "feed=FR SimonBarnett/bobiverse#3" in out
    assert "again=" in out
    # FR #14016: InFlightOffer heal may re-surface the held work row in the same scan.
    assert "giveup-still=" in out
    assert "nack-skip" in out
    assert "nack-left=FR SimonBarnett/bobiverse#2" in out
    assert "absent=0" in out


def test_join_priv_ops_simon_and_ears():
    subprocess.check_call(["dotnet", "build", str(HOST), "-c", "Release", "-v", "q"])
    out = run_host("join-priv")
    assert "SAMODE #flamingo +o bob-flamingo" in out
    assert "SAMODE #bobiverse +h bob-flamingo" in out
    assert "SAMODE #wonderland +o bob-flamingo" in out
    assert "WHOIS simon" in out
    assert "SAMODE #bobiverse +o simon" in out
    assert "SAMODE #walrus +o bob-walrus" in out
    assert "flamingo_console" not in out
    assert "bob-nope" not in out
    assert "already-op-samode=0" in out


def test_status_reports_version_uptime_queue_and_resync():
    subprocess.check_call(["dotnet", "build", str(HOST), "-c", "Release", "-v", "q"])
    out = run_host("status-facts")
    assert "unaccepted=2 accepted=1" in out
    assert "roster_age=90" in out
    assert "version=1.0.8" in out
    assert "uptime=0h 0m 4" in out
    live = run_host("status-live")
    version_line = next(line for line in live.splitlines() if line.startswith("version="))
    assert version_line != "version=1.0.8"
    assert version_line != "version=0"
    assert "+" in version_line


def test_transport_is_websocket_443():
    out = run_host("transport")
    assert "refuse irc://irc.example:6667/" in out
    assert "refuse ircs://irc.example:6697/" in out
    assert "refuse wss://irc.example:6697/" in out
    assert "ok wss://irc.example:443/" in out


def test_bare_argv_exit_2_and_host_pin_and_nick():
    assert "exit 2" in run_host("bare-argv")
    assert "exit 4" in run_host("host-pin", "redqueen", "walrus")
    assert "allowed" in run_host("host-pin", "walrus", "walrus")
    nick = run_host("nick-taken")
    assert "nick-taken" in nick
    assert "no-suffix" in nick


def test_appliance_env_wins():
    out = run_host("appliance")
    assert "from-env" in out
    assert "from-file" in out


def test_join_hold_flag():
    out = run_host("join-hold")
    assert "held" in out
    assert "ready" in out


def test_service_tests_do_not_call_command_suites():
    workflow = Path(__file__).resolve().parents[3] / ".github" / "workflows" / "build-jeeves-service.yml"
    text = workflow.read_text(encoding="utf-8")
    assert "jeeves/service/tests" in text
    assert "commands/" not in text.split("pytest")[-1]
    assert "dotnet publish" in text
    assert "jeeves-service.dll" in text
    assert "upload-artifact" in text
