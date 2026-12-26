"""MRB #14651 hostile pins: FR #14643 default fleet log opens before selftest."""
from __future__ import annotations

from repo_layout import ROOT

SERVICE = ROOT / "airc" / "scripts" / "airc_console_service.py"


def test_mrb14651_configure_log_file_before_selftest_in_main():
    text = SERVICE.read_text(encoding="utf-8")
    main_idx = text.index("def main(")
    marker = "FR #14643: always open the documented fleet log"
    assert marker in text
    log_block = text.index(marker, main_idx)
    cfg_idx = text.index("configure_log_file(log_path)", log_block)
    selftest_idx = text.index("if args.selftest", cfg_idx)
    assert cfg_idx < selftest_idx, "configure_log_file must run before selftest returns"


def test_mrb14651_no_bom_on_console_service():
    assert not SERVICE.read_bytes().startswith(b"\xef\xbb\xbf")