"""FR #14275: Weights MCP checkbox columns round-trip through save payload."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from repo_layout import REPO

WIN = sys.platform == "win32"
PS = shutil.which("powershell.exe") or shutil.which("powershell") or shutil.which("pwsh")
WEIGHTS = REPO / "bob" / "tray" / "dialogs" / "WeightsForm.cs"
CLIENT = REPO / "bob" / "tray" / "dialogs" / "BobModelsClient.cs"
BUILD = REPO / "bob" / "scripts" / "Build-BobDialogs.ps1"
MOCK_HOME = REPO / "bob" / "docs" / "mocks" / "agent-base" / "home.html"

PUBLISHED_MCPS = [
    {"id": "bob", "label": "Bob"},
    {"id": "plan", "label": "Plan"},
    {"id": "priority", "label": "Priority"},
    {"id": "jeeves", "label": "Jeeves"},
]

AGENTS = (
    ("Plan", "Grok Build"),
    ("Priority", "Grok Build"),
    ("Jeeves", "Grok Build"),
    ("Bob", "Grok Build"),
    ("Copilot", "Copilot"),
)


def _default_document(**mcps_overrides: dict) -> dict:
    agents = []
    for agent, cli in AGENTS:
        row = {
            "agent": agent,
            "cli": cli,
            "model": "",
            "context": "",
            "effort": "",
            "mcps": {
                "bob": False,
                "plan": False,
                "priority": False,
                "jeeves": False,
            },
        }
        if agent in mcps_overrides:
            row["mcps"].update(mcps_overrides[agent])
        agents.append(row)
    return {"publishedMcps": list(PUBLISHED_MCPS), "agents": agents}


class _ModelsHandler(BaseHTTPRequestHandler):
    store: dict | None = None
    last_put: dict | None = None

    def log_message(self, fmt: str, *args) -> None:  # noqa: A003
        return

    def do_GET(self) -> None:  # noqa: N802
        if self.path.split("?", 1)[0] != "/bob/v1/models":
            self.send_response(404)
            self.end_headers()
            return
        body = json.dumps(_ModelsHandler.store or _default_document(), separators=(",", ":")).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_PUT(self) -> None:  # noqa: N802
        if self.path.split("?", 1)[0] != "/bob/v1/models":
            self.send_response(404)
            self.end_headers()
            return
        length = int(self.headers.get("Content-Length") or "0")
        raw = self.rfile.read(length) if length else b""
        doc = json.loads(raw.decode("utf-8") or "{}")
        agents = doc.get("agents") if isinstance(doc, dict) else None
        if not isinstance(agents, list):
            self.send_response(400)
            self.end_headers()
            return
        _ModelsHandler.last_put = doc
        _ModelsHandler.store = {
            "publishedMcps": (_ModelsHandler.store or _default_document()).get("publishedMcps", PUBLISHED_MCPS),
            "agents": agents,
        }
        self.send_response(204)
        self.end_headers()


def _serve() -> tuple[HTTPServer, str]:
    httpd = HTTPServer(("127.0.0.1", 0), _ModelsHandler)
    _ModelsHandler.store = _default_document()
    _ModelsHandler.last_put = None
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    host, port = httpd.server_address
    return httpd, f"http://{host}:{port}/bob/v1/models"


def _build_tray(tmp_path: Path) -> Path:
    out_dir = tmp_path / "dlg"
    r = subprocess.run(
        [
            PS,
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(BUILD),
            "-RepoRoot",
            str(REPO),
            "-OutDir",
            str(out_dir),
        ],
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    exe = out_dir / "bob-tray.exe"
    assert exe.is_file()
    return exe


def test_fr14275_sources_pin_mcp_columns_and_mocks():
    w = WEIGHTS.read_text(encoding="utf-8-sig")
    c = CLIENT.read_text(encoding="utf-8-sig")
    assert "DataGridViewCheckBoxColumn" in w
    assert "publishedMcps" in c.lower() or "publishedMcps" in c
    assert "ParsePublishedMcps" in c
    assert "mcps" in c
    assert "RebuildMcpColumns" in w
    assert MOCK_HOME.is_file()
    mock = MOCK_HOME.read_text(encoding="utf-8")
    for entry in PUBLISHED_MCPS:
        assert entry["label"] in mock
    empty = (REPO / "bob" / "docs" / "mocks" / "agent-base" / "empty.html").read_text(encoding="utf-8")
    assert "Save" in empty and "disabled" in empty


@pytest.mark.skipif(not (WIN and PS), reason="needs Windows powershell dialog build")
def test_fr14275_weights_mcp_ticks_roundtrip_save_payload(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    httpd, url = _serve()
    try:
        monkeypatch.setenv("BOB_MODELS_URL", url)
        iso = tmp_path / "local"
        iso.mkdir()
        monkeypatch.setenv("LOCALAPPDATA", str(iso))
        tray = _build_tray(tmp_path)
        root = tmp_path / "root"
        root.mkdir()

        payload = _default_document(
            Plan={"bob": True, "plan": True},
            Jeeves={"jeeves": True, "bob": True},
        )
        save_in = tmp_path / "save-in.json"
        save_out = tmp_path / "save-out.json"
        save_in.write_text(json.dumps(payload), encoding="utf-8")

        p_save = subprocess.run(
            [
                str(tray),
                "--root",
                str(root),
                "--weights-save",
                str(save_in),
                "--text-out",
                str(save_out),
                "--no-engine",
            ],
            capture_output=True,
            text=True,
            timeout=120,
            env=os.environ.copy(),
        )
        assert p_save.returncode == 0, p_save.stdout + p_save.stderr + save_out.read_text(encoding="utf-8")

        put_doc = _ModelsHandler.last_put
        assert put_doc is not None
        plan = next(a for a in put_doc["agents"] if a["agent"] == "Plan")
        jeeves = next(a for a in put_doc["agents"] if a["agent"] == "Jeeves")
        for mcp_id in ("bob", "plan", "priority", "jeeves"):
            assert mcp_id in plan["mcps"], f"catalog id missing from PUT: {mcp_id}"
            assert mcp_id in jeeves["mcps"], f"catalog id missing from PUT: {mcp_id}"
        assert plan["mcps"]["bob"] is True
        assert plan["mcps"]["plan"] is True
        assert plan["mcps"]["priority"] is False
        assert jeeves["mcps"]["jeeves"] is True

        get_out = tmp_path / "get-out.json"
        p_get = subprocess.run(
            [
                str(tray),
                "--root",
                str(root),
                "--weights-get",
                str(get_out),
                "--no-engine",
            ],
            capture_output=True,
            text=True,
            timeout=60,
            env=os.environ.copy(),
        )
        assert p_get.returncode == 0, p_get.stdout + p_get.stderr
        get_doc = json.loads(get_out.read_text(encoding="utf-8"))
        assert get_doc.get("ok") is True
        assert len(get_doc.get("publishedMcps") or []) == len(PUBLISHED_MCPS)
        got_plan = next(a for a in get_doc["agents"] if a["agent"] == "Plan")
        assert got_plan["mcps"]["bob"] is True
        assert got_plan["mcps"]["plan"] is True
    finally:
        httpd.shutdown()
        httpd.server_close()