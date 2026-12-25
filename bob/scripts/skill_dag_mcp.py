"""FR #6862/#6901: local stdio skill-dag MCP (resolve, get_skill, status). No listen port.

FR #6901: resolve scores the job line against skill descriptions when the first
token is not FR/MRB/UAT/FIX and the line is not an exact skill id.
FR #7079: the same pass also scores hyphenated skill ids so spaced multi-word
seeds (not job types) are not empty.
FR #8225: an FR/MRB/UAT/FIX seed that maps via JOB_SEEDS but is missing from the
index returns ``unresolved`` / ``not_in_index`` (never a silent empty matched+skipped).
Empty resolve is not expected for job seats; check MCP ``--root`` / status.
FR #9330: resolve charges metadata (skips any single body over max_bytes); it
does not sum SKILL.md sizes across the depends_on closure.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

PROTOCOL = "2024-11-05"
DEFAULT_MAX_BYTES = 65536


def _ensure_script_dir_on_path() -> None:
    """FR #7991: import siblings (``skill_dag_index``) even under an MCP host.

    The one-shot CLI runs ``python <scripts>/skill_dag_mcp.py`` so the interpreter
    puts that directory on ``sys.path``. An MCP host may launch the same script
    through a wrapper/``-c``/stdin, where ``sys.path[0]`` is the host cwd instead.
    """
    here = str(Path(__file__).resolve().parent)
    if here not in sys.path:
        sys.path.insert(0, here)


_ensure_script_dir_on_path()

# FR #7908: test hook for the auto-report path (set to a callable in unit tests).
_AUTO_REPORT: Callable[[BaseException], Any] | None = None


def configure_stdio_utf8() -> None:
    """FR #7908: JSON-RPC stdio is UTF-8 even when the pipe encoding is cp1252.

    OpenCode launches this as a child with piped stdin/stdout; Python then uses
    the locale code page (cp1252) for ``sys.stdout``. A SKILL.md body containing
    ``>=``/``<->`` glyphs raised ``UnicodeEncodeError`` inside the write and the
    process exited, which the seat saw as ``MCP error -32000: Connection closed``.
    """
    for name in ("stdin", "stdout", "stderr"):
        stream = getattr(sys, name, None)
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            if name == "stdin":
                reconfigure(encoding="utf-8")
            else:
                reconfigure(encoding="utf-8", errors="backslashreplace")
        except Exception:  # noqa: BLE001 - never fail startup on a stdio tweak
            continue


def _report_exception(exc: BaseException) -> None:
    """FR #7908: log to stderr and the crash-report auto-report path. Never raises."""
    try:
        sys.stderr.write(f"skill-dag-mcp: {type(exc).__name__}: {exc}\n")
        sys.stderr.flush()
    except Exception:  # noqa: BLE001
        pass
    if _AUTO_REPORT is not None:
        try:
            _AUTO_REPORT(exc)
        except Exception:  # noqa: BLE001
            pass
        return
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return
    try:
        here = Path(__file__).resolve()
        common = here.parent.parent.parent / "common" / "scripts"
        if common.is_dir() and str(common) not in sys.path:
            sys.path.insert(0, str(common))
        import crash_report

        crash_report.report_exception(
            "skill-dag-mcp", type(exc), exc, exc.__traceback__
        )
    except Exception:  # noqa: BLE001 - reporting must never break the server
        pass


def write_json_line(outf, obj: Any) -> None:
    """Write one JSON-RPC line, ASCII-safe on a non-UTF-8 pipe. Never crashes on encode.

    FR #7908: prefer raw UTF-8 so skill bodies stay readable; fall back to
    ``ensure_ascii`` so a code-page stdout cannot raise ``UnicodeEncodeError``.
    """
    try:
        text = json.dumps(obj, ensure_ascii=False) + "\n"
        outf.write(text)
    except UnicodeError:
        outf.write(json.dumps(obj, ensure_ascii=True) + "\n")
    outf.flush()


JOB_SEEDS = {
    "FR": "bobiverse-bob-job-fr",
    "MRB": "bobiverse-bob-job-mrb",
    "UAT": "bobiverse-bob-job-uat",
    "FIX": "bobiverse-bob-job-fr",
}
_TOKEN_RE = re.compile(r"[a-z0-9]+", re.IGNORECASE)
_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "the",
        "and",
        "or",
        "to",
        "of",
        "for",
        "in",
        "on",
        "is",
        "are",
        "be",
        "with",
        "from",
        "by",
        "at",
        "as",
        "it",
        "this",
        "that",
        "do",
        "does",
        "please",
        "run",
        "via",
    }
)


def _tokens(text: str) -> set[str]:
    return {
        t
        for t in _TOKEN_RE.findall(str(text or "").lower())
        if len(t) > 1 and t not in _STOPWORDS
    }


# FR #8084: a bridge or worktree path shares the token "bob" with many skills.
# Those tokens must not pick a winner. A real job kind still maps via JOB_SEEDS.
_SCORE_NOISE = frozenset({"bob", "bridge", "worktree", "worktrees"})


def score_description(job_line: str, description: str) -> int:
    """Count overlapping content tokens between the job line and a skill description."""
    job = _tokens(job_line) - _SCORE_NOISE
    desc = _tokens(description)
    if not job or not desc:
        return 0
    return len(job & desc)


def score_seed(job_line: str, *, skill_id: str, description: str) -> int:
    """FR #7079: score the full seed against description and hyphenated skill id."""
    return max(
        score_description(job_line, description),
        score_description(job_line, skill_id),
    )


class JobSkillsRootRefused(ValueError):
    """Raised when a proposed job skills root is not the assigned worktree .grok/skills."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def job_skills_dir(worktree: Path) -> Path:
    """Assigned job worktree skill root (FR #6866)."""
    return (Path(worktree) / ".grok" / "skills").resolve()


def accept_job_skills_root(root: Path, *, assigned_worktree: Path) -> Path:
    """Accept only ``assigned_worktree/.grok/skills``; refuse sibling repo paths."""
    expected = job_skills_dir(assigned_worktree)
    try:
        got = Path(root).resolve()
    except OSError as exc:
        raise JobSkillsRootRefused(str(exc)) from exc
    if got != expected:
        raise JobSkillsRootRefused(f"refused {got}; expected {expected}")
    return got


def build_roots(
    *,
    base_roots: list[Path] | None = None,
    job_worktree: Path | None = None,
) -> tuple[list[Path], str]:
    """Compose allowlisted roots. Optional job worktree adds only that ``.grok/skills``."""
    roots = [Path(r) for r in (base_roots or [])]
    err = ""
    if job_worktree is not None:
        skills = Path(job_worktree) / ".grok" / "skills"
        if skills.is_dir():
            try:
                roots.append(accept_job_skills_root(skills, assigned_worktree=job_worktree))
            except JobSkillsRootRefused as exc:
                err = str(exc)
        # Missing skills dir: skip (optional root only after the path exists).
    # De-dupe while preserving order
    seen: set[str] = set()
    out: list[Path] = []
    for r in roots:
        key = str(r.resolve()) if r.exists() else str(r)
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
    return out, err


def read_job_worktree_pointer(path: Path | str | None) -> Path | None:
    """FR #7120: live pointer file, one worktree path (or empty)."""
    if not path:
        return None
    try:
        raw = Path(path).read_text(encoding="utf-8")
    except OSError:
        return None
    line = raw.strip().splitlines()[0].strip() if raw.strip() else ""
    return Path(line) if line else None


def roots_from_argv(argv: list[str] | None = None) -> list[Path]:
    """Parse ``--root`` / ``--job-worktree`` / ``--job-worktree-file`` (no stdio serve)."""
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument("--root", action="append", default=[])
    p.add_argument("--job-worktree", default=None)
    p.add_argument("--job-worktree-file", default=None)
    p.add_argument("--max-bytes", type=int, default=DEFAULT_MAX_BYTES)
    # FR #7449 / #7446: ignored seat marker for FR #6928 cmdline matching (bob_worker).
    p.add_argument("--seat-cwd", default=None)
    args, _unknown = p.parse_known_args(argv)
    base = [Path(r) for r in (args.root or [])]
    if not base and not args.job_worktree and not args.job_worktree_file:
        here = Path(__file__).resolve()
        pack = here.parents[1] / ".grok" / "skills"
        if pack.is_dir():
            base = [pack]
    job_wt = read_job_worktree_pointer(args.job_worktree_file)
    if job_wt is None and args.job_worktree:
        job_wt = Path(args.job_worktree)
    roots, err = build_roots(base_roots=base, job_worktree=job_wt)
    if err:
        raise JobSkillsRootRefused(err)
    return roots


def _parse_frontmatter(text: str) -> dict[str, Any]:
    if not text.startswith("---"):
        return {}
    rest = text[3:]
    end = rest.find("\n---")
    if end < 0:
        return {}
    block = rest[:end]
    meta: dict[str, Any] = {}
    key = ""
    folded_key = ""
    folded_lines: list[str] = []

    def flush_fold() -> None:
        nonlocal folded_key, folded_lines
        if folded_key:
            meta[folded_key] = " ".join(x for x in folded_lines if x).strip()
            folded_key = ""
            folded_lines = []

    for raw in block.splitlines():
        line = raw.rstrip()
        if folded_key:
            if line.startswith((" ", "\t")):
                folded_lines.append(line.strip())
                continue
            flush_fold()
        if not line.strip():
            continue
        if line.lstrip().startswith("- ") and key == "depends_on":
            item = line.split("-", 1)[1].strip().strip("\"'")
            meta.setdefault("depends_on", []).append(item)
            continue
        if ":" in line and not line.startswith(" "):
            key, val = line.split(":", 1)
            key = key.strip()
            val = val.strip().strip("\"'")
            if key == "depends_on":
                meta["depends_on"] = []
                if val and val not in ("[]",):
                    inner = val.strip("[]")
                    meta["depends_on"] = [p.strip().strip("\"'") for p in inner.split(",") if p.strip()]
            elif val in (">", "|", ">-", "|-", ">+", "|+"):
                folded_key = key
                folded_lines = []
            else:
                meta[key] = val
    flush_fold()
    meta.setdefault("depends_on", [])
    return meta


def _under_roots(path: Path, roots: list[Path]) -> bool:
    try:
        resolved = path.resolve()
    except OSError:
        return False
    for root in roots:
        try:
            resolved.relative_to(root.resolve())
            return True
        except ValueError:
            continue
    return False


class SkillDagServer:
    def __init__(
        self,
        *,
        roots: list[Path],
        max_bytes: int = DEFAULT_MAX_BYTES,
        job_worktree_file: Path | str | None = None,
        argv_job_worktree: Path | str | None = None,
    ) -> None:
        self.base_roots = [Path(r) for r in roots]
        self.job_worktree_file = Path(job_worktree_file) if job_worktree_file else None
        self.argv_job_worktree = Path(argv_job_worktree) if argv_job_worktree else None
        self.job_worktree: Path | None = None
        self.roots = list(self.base_roots)
        self.max_bytes = int(max_bytes or DEFAULT_MAX_BYTES)
        self.last_error = ""
        self.index_time = ""
        self.nodes: dict[str, dict[str, Any]] = {}
        self.sync_job_worktree()

    def sync_job_worktree(self) -> None:
        """FR #7120: re-read the pointer without restarting stdio."""
        wt = read_job_worktree_pointer(self.job_worktree_file)
        if wt is None:
            wt = self.argv_job_worktree
        roots, err = build_roots(base_roots=self.base_roots, job_worktree=wt)
        changed = [p.resolve() if p.exists() else p for p in roots] != [
            p.resolve() if p.exists() else p for p in self.roots
        ] or wt != self.job_worktree
        self.job_worktree = wt
        self.roots = roots
        if changed or not self.nodes:
            self.rebuild()
        if err:
            self.last_error = err

    def rebuild(self) -> None:
        nodes: dict[str, dict[str, Any]] = {}
        err = ""
        try:
            from skill_dag_index import (
                format_name_collisions,
                read_skill_markdown,
                scan_skills_with_collisions,
            )

            slim, collisions = scan_skills_with_collisions(self.roots)
            for item in slim:
                skill = Path(item["path"])
                text = (read_skill_markdown(skill) or "") if skill.is_file() else ""
                body = text
                if text.startswith("---"):
                    rest = text[3:]
                    cut = rest.find("\n---")
                    if cut >= 0:
                        body = rest[cut + 4 :]
                nodes[item["id"]] = {**item, "body": body}
            err = format_name_collisions(collisions)
        except Exception as exc:  # noqa: BLE001
            # FR #7991: name the missing module so a status line is actionable
            # (``ModuleNotFoundError: No module named 'skill_dag_index'``).
            err = f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__
        self.nodes = nodes
        self.index_time = _utc_now()
        self.last_error = err

    def tools_list(self) -> list[dict[str, Any]]:
        return [
            {
                "name": "resolve",
                "description": "Matched skill ids plus depends_on ancestors; skip when over budget.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"seed": {"type": "string"}},
                    "required": ["seed"],
                },
            },
            {
                "name": "get_skill",
                "description": "Return one SKILL.md body by skill id (name/skill) or path under configured roots.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string"},
                        "name": {"type": "string"},
                        "skill": {"type": "string"},
                    },
                },
            },
            {
                "name": "status",
                "description": "Index time, node count, last error.",
                "inputSchema": {"type": "object", "properties": {}},
            },
        ]

    def _seed_id(self, seed: str) -> str:
        """Map FR/MRB/UAT/FIX, else exact node id, else description score winner (FR #6901)."""
        raw = str(seed or "").strip()
        if not raw:
            return raw
        # first in JOB_SEEDS wins even when the seed also names a bridge or worktree (FR #8084).
        for part in _TOKEN_RE.findall(raw):
            key = part.upper()
            if key in JOB_SEEDS:
                return JOB_SEEDS[key]
        if raw in self.nodes:
            return raw
        first_raw = raw.split(None, 1)[0]
        if first_raw in self.nodes:
            return first_raw
        best_id = ""
        best_score = 0
        for nid, node in self.nodes.items():
            sc = score_seed(
                raw,
                skill_id=nid,
                description=str(node.get("description") or ""),
            )
            if sc > best_score or (sc == best_score and sc > 0 and (not best_id or nid < best_id)):
                best_score = sc
                best_id = nid
        return best_id if best_score > 0 else ""

    def _closure(self, seed_id: str) -> list[str]:
        seen: set[str] = set()
        order: list[str] = []

        def walk(sid: str) -> None:
            if sid in seen or sid not in self.nodes:
                return
            seen.add(sid)
            node = self.nodes[sid]
            for dep in node.get("depends_on") or []:
                walk(str(dep))
            order.append(sid)

        walk(seed_id)
        return order

    def resolve(self, seed: str) -> dict[str, Any]:
        sid = self._seed_id(seed)
        matched: list[dict[str, Any]] = []
        skipped: list[dict[str, Any]] = []
        if not sid:
            # FR #8225: silent empty matched+skipped looked like "expected for FR seats".
            return {
                "matched": matched,
                "skipped": skipped,
                "unresolved": True,
                "reason": "no_seed_match",
            }
        if sid not in self.nodes:
            # JOB_SEEDS / exact id mapped, but --root index never loaded that skill
            # (bound-only catalog, sparse install, wrong roots). Not an empty success.
            skipped.append({"id": sid, "reason": "not_in_index"})
            return {
                "matched": matched,
                "skipped": skipped,
                "unresolved": True,
                "reason": "not_in_index",
                "seed_id": sid,
            }
        used = 64
        order = self._closure(sid)
        # FR #6890: keep the seed first so a fat depends_on chain cannot crowd it out.
        # FR #9330: after the seed, keep closure topo order (depends_on before the seed
        # was walked) so direct/transitive deps pack before any later siblings.
        if sid in order:
            order = [sid] + [nid for nid in order if nid != sid]
        for nid in order:
            node = self.nodes[nid]
            item = {
                "id": node["id"],
                "description": node["description"],
                "depends_on": list(node["depends_on"]),
                "path": node["path"],
                "bytes": node["bytes"],
            }
            piece = json.dumps(item, ensure_ascii=False)
            meta_cost = len(piece.encode("utf-8"))
            # Resolve returns metadata only (bodies come from get_skill). Charge the
            # response/metadata budget, not the sum of SKILL.md sizes across the
            # closure --- summing bodies dropped depends_on (job-irc) after a large
            # MRB seed under DEFAULT_MAX_BYTES (FR #9330). Still refuse any single
            # body that exceeds max_bytes (S4 / get_skill would refuse it too).
            if int(node["bytes"] or 0) > self.max_bytes:
                skipped.append({"id": nid, "reason": "over_budget"})
                continue
            if used + meta_cost > self.max_bytes:
                skipped.append({"id": nid, "reason": "over_budget"})
                continue
            used += meta_cost
            matched.append(item)
        return {"matched": matched, "skipped": skipped}

    def _skill_arg(self, raw: str) -> str:
        text = str(raw or "").strip().replace("\\", "/").rstrip("/")
        if text.lower().endswith("/skill.md"):
            text = text[: -len("/skill.md")]
        if "/" in text:
            text = text.rsplit("/", 1)[-1]
        return text

    def get_skill(self, path: str) -> dict[str, Any]:
        raw = str(path or "").strip()
        if not raw:
            return {"ok": False, "reason": "not_found"}
        skill_id = self._skill_arg(raw)
        resolved: Path | None = None
        if skill_id and skill_id in self.nodes:
            try:
                resolved = Path(self.nodes[skill_id]["path"]).resolve()
            except OSError:
                resolved = None
        if resolved is None:
            try:
                p = Path(raw)
                if not p.exists():
                    return {"ok": False, "reason": "not_found"}
                resolved = p.resolve()
            except OSError:
                return {"ok": False, "reason": "not_found"}
        if not _under_roots(resolved, self.roots):
            return {"ok": False, "reason": "path_refused"}
        try:
            raw = resolved.read_bytes()
        except OSError:
            return {"ok": False, "reason": "not_found"}
        if len(raw) > self.max_bytes:
            return {"ok": False, "reason": "over_budget", "bytes": len(raw)}
        try:
            from skill_dag_index import read_skill_markdown

            body = read_skill_markdown(resolved) or ""
        except Exception:
            body = raw.decode("latin-1", errors="replace")
        return {"ok": True, "path": str(resolved), "body": body}

    def status(self) -> dict[str, Any]:
        return {
            "index_time": self.index_time,
            "node_count": len(self.nodes),
            "last_error": self.last_error,
            "job_worktree": str(self.job_worktree) if self.job_worktree else "",
            "roots": [str(p) for p in self.roots],
        }

    def call_tool(self, name: str, arguments: dict[str, Any] | None) -> dict[str, Any]:
        args = arguments or {}
        if name == "resolve":
            return self.resolve(str(args.get("seed") or args.get("job") or ""))
        if name == "get_skill":
            pick = str(args.get("path") or args.get("name") or args.get("skill") or "")
            return self.get_skill(pick)
        if name == "status":
            return self.status()
        return {"ok": False, "reason": "unknown_tool"}

    def handle_rpc(self, msg: dict[str, Any]) -> dict[str, Any] | None:
        method = str(msg.get("method") or "")
        mid = msg.get("id")
        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": mid,
                "result": {
                    "protocolVersion": PROTOCOL,
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "skill-dag", "version": "0.1.0"},
                },
            }
        if method == "notifications/initialized":
            return None
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": mid, "result": {"tools": self.tools_list()}}
        if method == "tools/call":
            self.sync_job_worktree()
            params = msg.get("params") or {}
            name = str(params.get("name") or "")
            result = self.call_tool(name, params.get("arguments") or {})
            text = json.dumps(result, ensure_ascii=False)
            return {
                "jsonrpc": "2.0",
                "id": mid,
                "result": {"content": [{"type": "text", "text": text}]},
            }
        if mid is None:
            return None
        return {
            "jsonrpc": "2.0",
            "id": mid,
            "error": {"code": -32601, "message": "method not found"},
        }


def serve_stdio(server: SkillDagServer, inf, outf) -> None:
    for line in inf:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        try:
            reply = server.handle_rpc(msg)
        except Exception as exc:
            # FR #7705: one bad tools/call must not close stdio. Do not use
            # -32000: OpenCode treats that code as Connection closed and loops.
            # FR #7908: log the exception to the auto-report path.
            _report_exception(exc)
            if msg.get("id") is None:
                continue
            reply = {
                "jsonrpc": "2.0",
                "id": msg.get("id"),
                "error": {"code": -32603, "message": type(exc).__name__},
            }
        if reply is None:
            continue
        try:
            write_json_line(outf, reply)
        except Exception as exc:  # noqa: BLE001 - never let one write kill stdio
            _report_exception(exc)
            if msg.get("id") is None:
                continue
            try:
                write_json_line(
                    outf,
                    {
                        "jsonrpc": "2.0",
                        "id": msg.get("id"),
                        "error": {"code": -32603, "message": type(exc).__name__},
                    },
                )
            except Exception:  # noqa: BLE001 - stdout is gone; nothing left to do
                break


def main(argv: list[str] | None = None) -> int:
    configure_stdio_utf8()
    p = argparse.ArgumentParser(description="FR #6862/#6866 stdio skill-dag MCP")
    p.add_argument("--root", action="append", default=[], help="Allowlisted skill root (repeatable)")
    p.add_argument(
        "--job-worktree",
        default=None,
        help="Optional assigned job worktree; adds only <wt>/.grok/skills when it exists (FR #6866)",
    )
    p.add_argument(
        "--job-worktree-file",
        default=None,
        help="FR #7120: reread this one-line worktree path on each tools/call (no stdio restart)",
    )
    p.add_argument(
        "--seat-cwd",
        default=None,
        help="FR #7449 / #7446: ignored seat marker for FR #6928 cmdline matching (bob_worker)",
    )
    p.add_argument("--max-bytes", type=int, default=DEFAULT_MAX_BYTES)
    # FR #7000: Cursor agent seats may lack a skill-dag MCP namespace in dynamic tools;
    # one-shot resolve/get_skill/status prints JSON on stdout (no stdio serve).
    p.add_argument(
        "--once",
        choices=("resolve", "get_skill", "status"),
        default=None,
        help="FR #7000: one-shot tool call (JSON on stdout) instead of MCP stdio",
    )
    p.add_argument("--seed", default="", help="With --once resolve: job seed (FR/MRB/UAT) or skill id")
    p.add_argument("--path", default="", help="With --once get_skill: SKILL.md path under a --root")
    args = p.parse_args(argv)
    _ = args.seat_cwd  # marker only; never used for roots
    try:
        roots = roots_from_argv(
            [
                *([f"--root={r}" for r in (args.root or [])]),
                "--max-bytes",
                str(args.max_bytes),
            ]
        )
    except JobSkillsRootRefused as exc:
        print(f"ERROR job-skills-root: {exc}", file=sys.stderr)
        return 2
    server = SkillDagServer(
        roots=roots,
        max_bytes=args.max_bytes,
        job_worktree_file=args.job_worktree_file,
        argv_job_worktree=args.job_worktree,
    )
    if args.once:
        if args.once == "resolve":
            result = server.resolve(str(args.seed or ""))
        elif args.once == "get_skill":
            result = server.get_skill(str(args.path or ""))
        else:
            result = server.status()
        write_json_line(sys.stdout, result)
        return 0
    serve_stdio(server, sys.stdin, sys.stdout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
