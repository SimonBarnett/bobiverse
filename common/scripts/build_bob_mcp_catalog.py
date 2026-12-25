"""FR #14871: export bobiverse skill books for SimonBarnett/bob-mcp ``catalog/`` + ``data/dag.json``.

Usage::

    python common/scripts/build_bob_mcp_catalog.py --out C:/path/to/bob-mcp
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import bob_mcp
import bob_skill_catalog as catalog

_CODE = re.compile(r"```.*?```|`[^`\n]*`", re.S)
_SECRET = re.compile(
    r"(password\s*=|github_pat_|ghp_[A-Za-z0-9]|BEGIN OPENSSH|AKIA[0-9A-Z]{16})",
    re.I,
)


def _is_bob_skill(folder: str) -> bool:
    return folder.startswith("bob-") or folder.startswith("bobiverse-bob")


def build(out_dir: Path, roots: list[Path]) -> tuple[int, int]:
    out_dir = out_dir.resolve()
    cat_dir = out_dir / "catalog"
    cat_dir.mkdir(parents=True, exist_ok=True)
    for child in cat_dir.iterdir():
        if child.is_dir():
            import shutil

            shutil.rmtree(child)

    records: list[dict] = []
    for rec in catalog.iter_skill_records(roots):
        folder = rec["name"]
        if not _is_bob_skill(folder):
            continue
        if _SECRET.search(_CODE.sub(" ", rec["skillMd"])):
            continue
        dest = cat_dir / folder
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "SKILL.md").write_text(rec["skillMd"], encoding="utf-8", newline="\n")
        meta = {
            "name": rec["name"],
            "title": rec["title"],
            "description": rec["description"],
        }
        (dest / "meta.json").write_text(
            json.dumps(meta, indent=2) + "\n", encoding="utf-8"
        )
        records.append(rec)

    ids = {r["name"] for r in records}
    edges: list[dict[str, str]] = []
    seen: set[str] = set()

    def add_edge(src: str, dep: str) -> None:
        if src not in ids or dep not in ids or src == dep:
            return
        key = f"{src}->{dep}"
        if key in seen:
            return
        seen.add(key)
        edges.append(
            {"from": f"skill:{src}", "to": f"skill:{dep}", "rel": "depends_on"}
        )

    for rec in records:
        for dep in rec.get("depends_on") or []:
            add_edge(rec["name"], dep)

    dag = {
        "nodes": [{"id": f"skill:{sid}"} for sid in sorted(ids)],
        "edges": edges,
    }
    data_dir = out_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "dag.json").write_text(
        json.dumps(dag, indent=2) + "\n", encoding="utf-8"
    )
    return len(records), len(edges)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Export bob-mcp catalog from bobiverse skills")
    p.add_argument("--out", required=True, help="bob-mcp repo root (catalog/ + data/)")
    args = p.parse_args(argv)
    n_skills, n_edges = build(Path(args.out), bob_mcp.default_roots())
    print(f"catalog {n_skills} skills, {n_edges} edges")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())