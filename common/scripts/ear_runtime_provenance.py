"""FR #11099: align scripts/provenance.txt runtime_* keys with on-disk ear scripts."""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

# Import only constants; irc_agent startup checks run only when frozen.
from irc_agent import EAR_RUNTIME_DISK_SCRIPTS, runtime_script_provenance_key


def sync_runtime_script_provenance_keys(scripts_dir: Path | str) -> tuple[bool, str]:
    """Rewrite runtime_* sha256 keys from installed bobreport/opencode_fuel bytes.

    Returns ``(changed, reason)``. Never logs script contents.
    """
    scripts = Path(scripts_dir)
    provenance = scripts / "provenance.txt"
    if not provenance.is_file():
        return False, "no-provenance"
    lines = provenance.read_text(encoding="utf-8").splitlines()
    key_to_line: dict[str, int] = {}
    ordered: list[str] = []
    for idx, line in enumerate(lines):
        if "=" not in line:
            ordered.append(line)
            continue
        key, _val = line.split("=", 1)
        key = key.strip()
        key_to_line[key] = len(ordered)
        ordered.append(line)
    changed = False
    for name in EAR_RUNTIME_DISK_SCRIPTS:
        path = scripts / name
        if not path.is_file():
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest().lower()
        prov_key = runtime_script_provenance_key(name)
        new_line = f"{prov_key}={digest}"
        if prov_key in key_to_line:
            pos = key_to_line[prov_key]
            old = ordered[pos]
            if old.split("=", 1)[-1].strip().lower() != digest:
                ordered[pos] = new_line
                changed = True
        else:
            ordered.append(new_line)
            key_to_line[prov_key] = len(ordered) - 1
            changed = True
    if not changed:
        return False, "unchanged"
    body = "\n".join(ordered)
    if body and not body.endswith("\n"):
        body += "\n"
    provenance.write_text(body, encoding="utf-8")
    return True, "updated"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Sync ear runtime script hashes into provenance.txt")
    p.add_argument("--scripts", required=True, help="InstallRoot scripts directory")
    args = p.parse_args(argv)
    changed, reason = sync_runtime_script_provenance_keys(args.scripts)
    print(f"ear_runtime_provenance: changed={int(changed)} reason={reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())