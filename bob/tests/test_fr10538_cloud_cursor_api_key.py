"""FR #10538: ear cloud seats resolve Cursor Cloud Agents API key."""
from __future__ import annotations

import ear_cloud_workers as ecw


def test_fr10538_env_cursor_api_key_wins(tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "cursor.api.key").write_text("from-file\n", encoding="utf-8")
    assert (
        ecw.resolve_cursor_cloud_api_key(tmp_path, {"CURSOR_API_KEY": "from-env"})
        == "from-env"
    )


def test_fr10538_install_config_cursor_api_key(tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "cursor.api.key").write_text("  key_line_one  \n", encoding="utf-8")
    assert ecw.resolve_cursor_cloud_api_key(tmp_path, {}) == "key_line_one"


def test_fr10538_missing_key_empty(tmp_path):
    assert ecw.resolve_cursor_cloud_api_key(tmp_path, {}) == ""


def test_fr10538_bob_config_layout(tmp_path):
    cfg = tmp_path / "bob" / "config"
    cfg.mkdir(parents=True)
    (cfg / "cursor.api.key").write_text("nested\n", encoding="utf-8")
    assert ecw.resolve_cursor_cloud_api_key(tmp_path, {}) == "nested"