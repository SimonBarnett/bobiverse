"""MRB #14330: Global tray mutex + webhook verb docs (GET|HEAD, gitcust PUT/PATCH, models 405)."""
from __future__ import annotations

import re
from pathlib import Path

import bob_webhook_docs as docs
from repo_layout import ROOT

COMMON_CS = ROOT / "bob" / "tray" / "dialogs" / "BobDialogsCommon.cs"
BOB_TRAY = ROOT / "bob" / "tray" / "dialogs" / "BobTray.cs"
WATCH = ROOT / "bob" / "tray" / "tools" / "Watch-BobTray.ps1"


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8-sig")


def test_mrb14330_tray_single_uses_global_mutex_first():
    t = _read(COMMON_CS)
    assert "TraySingle" in t
    assert "Global\\\\Bobiverse_" in t or 'Global\\Bobiverse_' in t
    tray_fn = t[t.find("TraySingle") : t.find("static bool SingleNamed")]
    assert "true" in tray_fn
    assert "Local\\\\Bobiverse_" in t or 'Local\\Bobiverse_' in t


def test_mrb14330_bob_tray_calls_tray_single_not_local_single():
    t = _read(BOB_TRAY)
    main = t[t.find("static int Main") :]
    assert "TraySingle" in main
    assert "Common.TraySingle(Common.TrayMutexKey(root))" in main
    assert re.search(
        r"!\s*timing\s*&&\s*dumpMenu\.Length\s*==\s*0\s*&&\s*!Common\.TraySingle",
        main,
    )


def test_mrb14330_watch_bob_tray_exits_before_tray_service_on_duplicate():
    t = _read(WATCH)
    assert "Get-BobTrayGlobalMutexName" in t
    assert 'Global\\Bobiverse_' in t or "Global\\\\Bobiverse_" in t
    assert "Test-BobTraySingleInstance" in t
    idx_exit = t.find("if (-not (Test-BobTraySingleInstance -Root $RepoRoot)) { exit 0 }")
    idx_service = t.find("$script:trayServiceName = 'ircBob'")
    assert idx_exit > 0 and idx_service > idx_exit


def test_mrb14330_webhook_registry_lists_head_on_safe_reads():
    by_slug = {e.slug: e for e in docs.inbound_entries()}
    for slug in (
        "report-get",
        "gitcust-get",
        "models-get",
        "builds-get",
        "intake-get",
        "jira-get",
        "hours-get",
    ):
        assert "HEAD" in by_slug[slug].method.upper(), slug


def test_mrb14330_models_get_docs_post_delete_405_not_on_put_entry():
    models = next(e for e in docs.inbound_entries() if e.slug == "models-get")
    assert "405" in (models.status_codes or "")
    assert "models/refresh" in (models.status_codes or "")
    put = next(e for e in docs.inbound_entries() if e.slug == "models-put")
    assert put.method.upper() == "PUT"


def test_mrb14330_gitcust_post_entry_lists_put_patch():
    post = next(e for e in docs.inbound_entries() if e.slug == "gitcust-post")
    methods = {m.strip().upper() for m in post.method.split("|")}
    assert methods >= {"POST", "PUT", "PATCH"}