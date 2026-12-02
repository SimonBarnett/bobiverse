"""t781u/t782u: the install dir is a sparse git work tree (<product>/ + common/ only), fast-forwarded on service start.

The "remote" is a local bare repo with the split layout; Sync-BobiverseFromRepo.ps1 runs for real against it with BOB_AI_ROOT /
BOBIVERSE_REMOTE pointed at temp dirs (nothing touches the machine's real C:\\ai or GitHub).
"""
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

from repo_layout import REPO

pytestmark = pytest.mark.skipif(sys.platform != "win32" or not shutil.which("git"), reason="windows + git harness")

SYNC = REPO / "common" / "scripts" / "Sync-BobiverseFromRepo.ps1"
IDENT = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]


def git(cwd, *a, check=True):
    r = subprocess.run(["git", *IDENT, "-c", "core.autocrlf=false", "-C", str(cwd), *a], capture_output=True, text=True)
    if check:
        assert r.returncode == 0, (a, r.stdout, r.stderr)
    return r


def write(p: Path, text: str):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="\n")


def plant_stale_rebase_install(r: Path, branch: str = "fr-stale-11873") -> None:
    """Leave a clean detached checkout mid-rebase (install-root stale state)."""
    git(r, "switch", "-q", "-c", branch)
    write(r / "bob/scripts/stale_rebase.ps1", "# stale rebase\n")
    git(r, "add", "-A")
    git(r, "commit", "-q", "-m", "stale rebase tip")
    head = git(r, "rev-parse", "HEAD").stdout.strip()
    onto = git(r, "rev-parse", "main").stdout.strip()
    git_dir_raw = git(r, "rev-parse", "--git-dir").stdout.strip()
    git_dir = Path(git_dir_raw) if Path(git_dir_raw).is_absolute() else (r / git_dir_raw).resolve()
    rb = git_dir / "rebase-merge"
    rb.mkdir(parents=True, exist_ok=True)
    (rb / "head-name").write_text(f"refs/heads/{branch}\n", encoding="utf-8", newline="\n")
    (rb / "onto").write_text(onto + "\n", encoding="utf-8", newline="\n")
    (rb / "orig-head").write_text(head + "\n", encoding="utf-8", newline="\n")
    (rb / "msgnum").write_text("1\n", encoding="utf-8", newline="\n")
    (rb / "end").write_text("1\n", encoding="utf-8", newline="\n")
    (rb / "git-rebase-todo").write_text(f"pick {head} stale\n", encoding="utf-8", newline="\n")
    git(r, "checkout", "--detach", head)


@pytest.fixture()
def world(tmp_path):
    """seed clone -> bare 'remote' with the split layout; ai root + install dirs under tmp."""
    seed = tmp_path / "seed"
    seed.mkdir()
    git(seed, "init", "-q", "-b", "main")
    write(seed / "common/VERSION", "9.9.9\n")
    write(seed / "common/scripts/c1.ps1", "# common 1\n")
    write(seed / "bob/scripts/b1.ps1", "# bob 1\n")
    write(seed / "bob/scripts/b2.ps1", "# bob 2\n")
    write(seed / "bob/tray/tools/Watch-BobTray.ps1", "# tray v1\n")
    write(seed / "bob/tray/src/BobBridge.psm1", "# bridge v1\n")
    write(seed / "bob/tray/src/VERSION", "0.0.0-tray\n")
    write(seed / "bob/tray/assets/icon.txt", "icon\n")
    write(seed / "jeeves/scripts/j1.ps1", "# jeeves 1\n")
    write(seed / "airc/scripts/a1.ps1", "# airc 1\n")
    write(seed / "README.md", "root readme\n")
    write(seed / "conftest.py", "# root conftest\n")
    git(seed, "add", "-A")
    git(seed, "commit", "-q", "-m", "init")
    bare = tmp_path / "remote.git"
    subprocess.run(["git", "clone", "-q", "--bare", str(seed), str(bare)], check=True, capture_output=True)
    git(seed, "remote", "add", "origin", str(bare))
    git(seed, "branch", "-u", "origin/main", check=False)

    class W:
        pass

    w = W()
    w.tmp, w.seed, w.bare = tmp_path, seed, bare
    w.ai = tmp_path / "ai"
    w.ai.mkdir()

    def root(product):
        r = w.ai / product
        r.mkdir(exist_ok=True)
        return r

    def upstream(path, text, msg="up", version=None):
        write(seed / path, text)
        if version:
            write(seed / "common/VERSION", version + "\n")
        git(seed, "add", "-A")
        git(seed, "commit", "-q", "-m", msg)
        git(seed, "push", "-q", "origin", "main")

    def sync(product, extra_env=None, remote=None, root_dir=None):
        env = {k: v for k, v in os.environ.items() if k not in (
            "BOBIVERSE_REPO", "BOBIVERSE_NO_UPDATE", "BOBIVERSE_KEEP_BRANCH", "BOB_AI_ROOT",
            "BOBIVERSE_REMOTE", "BOBIVERSE_SYNC_FROM_REPO")}
        env["BOB_AI_ROOT"] = str(w.ai)
        env["BOBIVERSE_REMOTE"] = str(remote or bare)
        # FR #3289 / #4478: airc defaults sync_from_repo=off; harness must opt in or airc
        # exits 0 with no .git and the sparse-bootstrap pin looks like a false pass.
        env["BOBIVERSE_SYNC_FROM_REPO"] = "1"
        env.update(extra_env or {})
        t0 = time.time()
        # FR #1565 / #2926: live ARP DisplayVersion on bob/airc would heal VERSION away from the fixture;
        # tests pass -ArpVersionOverride none so clone common/VERSION wins.
        r = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SYNC), "-Product", product,
                            "-InstallRoot", str(root_dir or root(product)),
                            "-ArpVersionOverride", "none"], capture_output=True, text=True, timeout=240, env=env)
        r.elapsed = time.time() - t0
        r.text = r.stdout + r.stderr
        return r

    w.root, w.upstream, w.sync = root, upstream, sync
    return w


def seed_install(r: Path):
    write(r / "scripts/old.ps1", "# pre-existing installed script\n")
    write(r / "VERSION", "0.0.1\n")
    write(r / "config/secret.txt", "keep me\n")
    write(r / "home/state.json", "{}\n")


def test_airc_sync_off_exits_0_without_git(world):
    """FR #3289 / #4478: airc without sync opt-in soft-skips; must not leave a half-bootstrap."""
    r = world.root("airc")
    seed_install(r)
    out = world.sync("airc", extra_env={"BOBIVERSE_SYNC_FROM_REPO": "0"})
    assert out.returncode == 0, out.text
    assert not (r / ".git").exists()
    assert "sync_from_repo=off" in out.text.lower()
    assert "fr #3289" in out.text.lower() or "3289" in out.text


@pytest.mark.parametrize("product,other", [("bob", ("jeeves", "airc")), ("jeeves", ("bob", "airc")), ("airc", ("bob", "jeeves"))])
def test_bootstrap_sparse_only_own_subtree_plus_common(world, product, other):
    r = world.root(product)
    seed_install(r)
    out = world.sync(product)
    assert out.returncode == 0, out.text
    assert (r / ".git").is_dir()
    # tracked tree = <product>/ + common/ and NOTHING else (no sibling products, no repo-root files)
    assert (r / product / "scripts" / f"{product[0]}1.ps1").is_file()
    assert (r / "common/scripts/c1.ps1").is_file() and (r / "common/VERSION").is_file()
    for o in other:
        assert not (r / o).exists(), o
    assert not (r / "README.md").exists() and not (r / "conftest.py").exists()
    # flat runtime composed from it, VERSION from common/VERSION, pre-existing files + config + home untouched
    assert (r / "scripts" / f"{product[0]}1.ps1").is_file() and (r / "scripts/c1.ps1").is_file()
    assert not (r / "scripts" / f"{other[0][0]}1.ps1").exists()
    assert (r / "VERSION").read_text().strip() == "9.9.9"
    assert (r / "scripts/old.ps1").read_text().startswith("# pre-existing")
    assert (r / "config/secret.txt").read_text() == "keep me\n" and (r / "home/state.json").is_file()
    # git view: on main tracking origin/main, clean (flat files hidden by info/exclude)
    assert git(r, "symbolic-ref", "--short", "HEAD").stdout.strip() == "main"
    assert git(r, "rev-parse", "--abbrev-ref", "main@{upstream}").stdout.strip() == "origin/main"
    assert git(r, "status", "--porcelain").stdout.strip() == ""
    assert "bootstrap" in out.text.lower()


def test_next_start_fast_forwards_and_recomposes(world):
    r = world.root("bob")
    seed_install(r)
    assert world.sync("bob").returncode == 0
    world.upstream("bob/scripts/b1.ps1", "# bob 1 v2\n", version="9.9.10")
    out = world.sync("bob")
    assert out.returncode == 0, out.text
    assert (r / "bob/scripts/b1.ps1").read_text() == "# bob 1 v2\n"
    assert (r / "scripts/b1.ps1").read_text() == "# bob 1 v2\n"
    assert (r / "VERSION").read_text().strip() == "9.9.10"
    assert git(r, "rev-parse", "HEAD").stdout == git(world.bare, "rev-parse", "main").stdout
    assert "fast-forwarded" in out.text


def test_local_uncommitted_edit_survives_non_overlapping_ff(world):
    r = world.root("bob")
    assert world.sync("bob").returncode == 0
    write(r / "bob/scripts/b2.ps1", "# MY LOCAL EDIT\n")
    world.upstream("bob/scripts/b1.ps1", "# bob 1 v2\n")
    out = world.sync("bob")
    assert out.returncode == 0, out.text
    assert (r / "bob/scripts/b2.ps1").read_text() == "# MY LOCAL EDIT\n"
    assert (r / "bob/scripts/b1.ps1").read_text() == "# bob 1 v2\n"


def test_overlapping_local_edit_blocks_ff_but_never_start_or_work(world):
    r = world.root("bob")
    assert world.sync("bob").returncode == 0
    head = git(r, "rev-parse", "HEAD").stdout
    write(r / "bob/scripts/b1.ps1", "# MY LOCAL EDIT\n")
    world.upstream("bob/scripts/b1.ps1", "# upstream change\n")
    out = world.sync("bob")
    assert out.returncode == 0, out.text
    assert (r / "bob/scripts/b1.ps1").read_text() == "# MY LOCAL EDIT\n"
    assert git(r, "rev-parse", "HEAD").stdout == head
    assert "ff-only not possible" in out.text


def test_fr7301_safe_directory_is_scoped_not_star():
    c = _t("common/scripts/Bobiverse-Common.ps1")
    assert "function Get-BobiverseGitSafeDirectory" in c
    assert "-c', 'safe.directory=*'" not in c
    assert "FR #7301" in c
    info = _t("bob/tray/tools/Get-BobInstallInfo.ps1")
    assert "safe.directory=*" not in info
    assert "safe.directory=" in info


def test_diverged_local_commit_is_kept(world):
    r = world.root("bob")
    assert world.sync("bob").returncode == 0
    write(r / "bob/scripts/b2.ps1", "# local commit\n")
    git(r, "add", "bob/scripts/b2.ps1")
    git(r, "commit", "-q", "-m", "local work")
    mine = git(r, "rev-parse", "HEAD").stdout
    world.upstream("bob/scripts/b1.ps1", "# upstream change\n")
    out = world.sync("bob")
    assert out.returncode == 0, out.text
    assert git(r, "rev-parse", "HEAD").stdout == mine           # no merge, no reset
    assert (r / "bob/scripts/b2.ps1").read_text() == "# local commit\n"
    assert git(r, "log", "-1", "--format=%s").stdout.strip() == "local work"
    stamp = r / "logs" / "sync-diverged.json"
    assert stamp.is_file(), out.text
    second = world.sync("bob")
    assert second.returncode == 0, second.text
    assert "sync-skip-diverged" in second.text
    assert "fetch --prune" not in second.text or "sync-skip-diverged" in second.text
    assert git(r, "rev-parse", "HEAD").stdout == mine


def test_agent_branch_is_left_alone_but_origin_is_fetched(world):
    """FR 020 / FR #3622: clean agent branch stays put; origin is fetched; flat compose uses agent tip."""
    r = world.root("jeeves")
    assert world.sync("jeeves").returncode == 0
    git(r, "switch", "-q", "-c", "fix/my-work")
    write(r / "jeeves/scripts/j1.ps1", "# agent change\n")
    git(r, "commit", "-q", "-am", "agent commit")
    mine = git(r, "rev-parse", "HEAD").stdout
    world.upstream("jeeves/scripts/j1.ps1", "# upstream jeeves\n")
    out = world.sync("jeeves")
    assert out.returncode == 0, out.text
    assert git(r, "symbolic-ref", "--short", "HEAD").stdout.strip() == "fix/my-work"
    assert git(r, "rev-parse", "HEAD").stdout == mine
    assert git(r, "rev-parse", "origin/main").stdout == git(world.bare, "rev-parse", "main").stdout   # fetched
    # the running (flat) copy is built from the agent's branch work (FR #3622 tip-ok)
    assert (r / "scripts/j1.ps1").read_text() == "# agent change\n"
    assert "fix/my-work" in out.text
    assert "sync-skip-stale-worktree" not in out.text
    assert "; dirty" not in out.text


def test_fr1157_stale_behind_branch_returns_to_main(world):
    """FR #1157: clean tip that is an ancestor of origin/main auto-switches back to main + ff."""
    r = world.root("jeeves")
    assert world.sync("jeeves").returncode == 0
    git(r, "switch", "-q", "-c", "fix/stale-behind")
    world.upstream("jeeves/scripts/j1.ps1", "# upstream after branch\n", version="9.9.10")
    out = world.sync("jeeves")
    assert out.returncode == 0, out.text
    assert git(r, "symbolic-ref", "--short", "HEAD").stdout.strip() == "main"
    assert "worktree-return-main" in out.text
    assert (r / "scripts/j1.ps1").read_text() == "# upstream after branch\n"
    assert (r / "VERSION").read_text().strip() == "9.9.10"


def test_fr1157_upstream_gone_returns_to_main(world):
    """FR #1157: clean branch whose remote-tracking upstream was deleted returns to main."""
    r = world.root("jeeves")
    assert world.sync("jeeves").returncode == 0
    git(r, "switch", "-q", "-c", "fix/resync-paginate-open-issues")
    write(r / "jeeves/scripts/j1.ps1", "# local tip after squash-style unique commit\n")
    git(r, "commit", "-q", "-am", "agent tip")
    git(r, "push", "-q", "-u", "origin", "fix/resync-paginate-open-issues")
    # Remote branch deleted (typical after PR merge); local still tracks gone upstream.
    git(world.bare, "branch", "-D", "fix/resync-paginate-open-issues")
    git(r, "fetch", "-q", "--prune", "origin", check=False)
    world.upstream("jeeves/scripts/j1.ps1", "# main after merge\n", version="9.9.11")
    out = world.sync("jeeves")
    assert out.returncode == 0, out.text
    assert git(r, "symbolic-ref", "--short", "HEAD").stdout.strip() == "main"
    assert "worktree-return-main" in out.text
    assert "upstream gone" in out.text
    assert (r / "VERSION").read_text().strip() == "9.9.11"


def test_fr1157_keep_branch_opt_out(world):
    r = world.root("jeeves")
    assert world.sync("jeeves").returncode == 0
    git(r, "switch", "-q", "-c", "fix/keep-me")
    world.upstream("jeeves/scripts/j1.ps1", "# upstream\n")
    out = world.sync("jeeves", {"BOBIVERSE_KEEP_BRANCH": "1"})
    assert out.returncode == 0, out.text
    assert git(r, "symbolic-ref", "--short", "HEAD").stdout.strip() == "fix/keep-me"
    assert "worktree-return-main" not in out.text


def test_fr1157_dirty_off_main_left_alone(world):
    r = world.root("jeeves")
    assert world.sync("jeeves").returncode == 0
    # Seed flat scripts with a known MSI-like payload so FR #3622 skip is observable.
    write(r / "scripts/j1.ps1", "# MSI flat payload\n")
    git(r, "switch", "-q", "-c", "fix/dirty-stale")
    world.upstream("jeeves/scripts/j1.ps1", "# upstream\n")
    write(r / "jeeves/scripts/j1.ps1", "# dirty local\n")  # uncommitted
    out = world.sync("jeeves")
    assert out.returncode == 0, out.text
    assert git(r, "symbolic-ref", "--short", "HEAD").stdout.strip() == "fix/dirty-stale"
    assert (r / "jeeves/scripts/j1.ps1").read_text() == "# dirty local\n"
    assert "fetched only" in out.text
    assert "; dirty" in out.text
    # FR #2982 / #3622: dirty off-main must not compose dirty tree over MSI flat files
    assert "sync-skip-stale-worktree" in out.text
    assert (r / "scripts/j1.ps1").read_text() == "# MSI flat payload\n"


def test_fr4895_dirty_matches_main_returns_to_main(world):
    """FR #4895: dirty off-main hotpatch that already matches origin/main returns to main.

    Install left on fr-* with a hotpatch equal to main tip: porcelain dirty blocked
    FR #1157 clean return and stranded ff/compose. Unique dirty work must still be
    left alone (see test_fr1157_dirty_off_main_left_alone).
    """
    r = world.root("jeeves")
    assert world.sync("jeeves").returncode == 0
    git(r, "switch", "-q", "-c", "fr-hotpatch-stale")
    world.upstream("jeeves/scripts/j1.ps1", "# main tip after merge\n", version="9.9.12")
    git(r, "fetch", "-q", "origin")
    # Hotpatch only the changed file to match origin/main; other tracked files still lag
    # (real install: SeatDisk hotpatch while HEAD stays on stale fr tip).
    write(r / "jeeves/scripts/j1.ps1", "# main tip after merge\n")
    assert git(r, "status", "--porcelain").stdout.strip()
    assert git(r, "diff", "--quiet", "origin/main", "--", "jeeves/scripts/j1.ps1", check=False).returncode == 0
    assert git(r, "diff", "--quiet", "origin/main", check=False).returncode != 0  # whole tree still behind
    out = world.sync("jeeves")
    assert out.returncode == 0, out.text
    assert git(r, "symbolic-ref", "--short", "HEAD").stdout.strip() == "main"
    assert "worktree-return-main" in out.text
    assert "4895" in out.text or "matches origin/main" in out.text
    assert (r / "jeeves/scripts/j1.ps1").read_text() == "# main tip after merge\n"
    assert (r / "VERSION").read_text().strip() == "9.9.12"


def test_fr2944_unborn_empty_master_heals_to_main(world):
    """FR #2944: existing .git with unborn HEAD (empty master / no commits) must checkout origin/main.

    Live ionos installs sometimes had .git left after init+fetch without a successful first
    checkout; Sync skipped bootstrap (because .git exists) and stranded on master with
    'No commits yet', so workers could not branch/commit from the install dir.
    """
    r = world.root("bob")
    seed_install(r)
    git(r, "init", "-q", "-b", "master")
    git(r, "remote", "add", "origin", str(world.bare))
    git(r, "config", "core.longpaths", "true")
    git(r, "sparse-checkout", "set", "--no-cone", "/bob/", "/common/")
    assert git(r, "rev-parse", "--verify", "HEAD", check=False).returncode != 0
    assert git(r, "symbolic-ref", "--short", "HEAD").stdout.strip() == "master"
    out = world.sync("bob")
    assert out.returncode == 0, out.text
    assert git(r, "symbolic-ref", "--short", "HEAD").stdout.strip() == "main"
    assert git(r, "rev-parse", "--verify", "HEAD", check=False).returncode == 0
    assert (r / "bob/scripts/b1.ps1").is_file() and (r / "common/VERSION").is_file()
    assert (r / "scripts/b1.ps1").is_file() and (r / "scripts/c1.ps1").is_file()
    assert (r / "config/secret.txt").read_text() == "keep me\n"
    assert "worktree-heal-unborn" in out.text
    assert git(r, "status", "--porcelain").stdout.strip() == ""


def test_agent_can_branch_commit_and_push_from_the_install_dir(world):
    r = world.root("bob")
    assert world.sync("bob").returncode == 0
    git(r, "switch", "-q", "-c", "fix/from-install-dir")
    write(r / "bob/scripts/new_tool.ps1", "# new\n")
    git(r, "add", "bob/scripts/new_tool.ps1")
    git(r, "commit", "-q", "-m", "add tool")
    git(r, "push", "-q", "-u", "origin", "fix/from-install-dir")
    assert "fix/from-install-dir" in git(world.bare, "branch", "--list").stdout
    assert git(world.bare, "show", "fix/from-install-dir:bob/scripts/new_tool.ps1").stdout == "# new\n"


def test_offline_first_start_creates_nothing_and_never_fails(world):
    r = world.root("bob")
    seed_install(r)
    out = world.sync("bob", remote=world.tmp / "does-not-exist.git")
    assert out.returncode in (0, 2), out.text
    assert not (r / ".git").exists()                              # half-made repo cleaned up
    assert (r / "scripts/old.ps1").is_file() and (r / "VERSION").read_text().strip() == "0.0.1"
    assert out.elapsed < 90


def test_offline_later_start_keeps_the_tree(world):
    r = world.root("bob")
    assert world.sync("bob").returncode == 0
    head = git(r, "rev-parse", "HEAD").stdout
    gone = world.tmp / "gone.git"
    world.bare.rename(gone)
    out = world.sync("bob")
    assert out.returncode == 0, out.text
    assert git(r, "rev-parse", "HEAD").stdout == head and (r / "scripts/b1.ps1").is_file()
    assert "fetch failed" in out.text


def test_opt_out_bobiverse_no_update(world):
    r = world.root("bob")
    seed_install(r)
    out = world.sync("bob", {"BOBIVERSE_NO_UPDATE": "1"})
    assert out.returncode == 0 and "BOBIVERSE_NO_UPDATE=1" in out.text
    assert not (r / ".git").exists() and (r / "VERSION").read_text().strip() == "0.0.1"


def test_in_progress_merge_is_not_touched(world):
    r = world.root("bob")
    assert world.sync("bob").returncode == 0
    (r / ".git" / "MERGE_HEAD").write_text(git(r, "rev-parse", "HEAD").stdout)
    world.upstream("bob/scripts/b1.ps1", "# upstream\n")
    out = world.sync("bob")
    assert out.returncode == 0 and "operation in progress" in out.text
    assert (r / "bob/scripts/b1.ps1").read_text() == "# bob 1\n"


def test_in_progress_merge_on_linked_worktree_is_not_touched(world):
    """PR #4444: .git is a file in a linked worktree; Test-Path .git/MERGE_HEAD misses it."""
    r = world.root("bob")
    assert world.sync("bob").returncode == 0
    wt = world.tmp / "bob-linked-wt"
    git(r, "worktree", "add", "-q", "-b", "wt-main", str(wt))
    assert (wt / ".git").is_file()
    git(wt, "checkout", "-q", "-b", "side-merge")
    write(wt / "bob/scripts/b1.ps1", "# side\n")
    git(wt, "add", "-A")
    git(wt, "commit", "-q", "-m", "side")
    git(wt, "checkout", "-q", "wt-main")
    git(wt, "merge", "--no-commit", "--no-ff", "side-merge", check=False)
    assert git(wt, "rev-parse", "-q", "--verify", "MERGE_HEAD", check=False).returncode == 0
    assert not (wt / ".git" / "MERGE_HEAD").exists()
    world.upstream("bob/scripts/b2.ps1", "# upstream b2\n")
    out = world.sync("bob", root_dir=wt)
    assert out.returncode == 0 and "operation in progress" in out.text
    assert "MERGE_HEAD" in out.text
    assert (wt / "bob/scripts/b2.ps1").read_text() != "# upstream b2\n"


def test_fr11873_stale_detached_rebase_returns_to_main(world):
    """FR #11873: stale install rebase (not a live seat) quits and ff composes main."""
    r = world.root("bob")
    assert world.sync("bob").returncode == 0
    plant_stale_rebase_install(r)
    assert git(r, "rev-parse", "--git-path", "rebase-merge").returncode == 0
    world.upstream("bob/scripts/b1.ps1", "# upstream after heal\n", msg="after heal")
    out = world.sync("bob")
    assert out.returncode == 0, out.text
    assert "worktree-rebase-quit" in out.text and "11873" in out.text
    assert git(r, "symbolic-ref", "--short", "HEAD", check=False).stdout.strip() == "main"
    assert (r / "bob/scripts/b1.ps1").read_text() == "# upstream after heal\n"


def test_fr11873_fresh_seat_marker_leaves_rebase(world):
    """FR #11873: protected fresh .bobiverse-seat still blocks install heal."""
    r = world.root("bob")
    assert world.sync("bob").returncode == 0
    plant_stale_rebase_install(r)
    write(r / ".bobiverse-seat", '{"nick":"seat","pid":0,"issue":1,"repo":"SimonBarnett/bobiverse"}\n')
    world.upstream("bob/scripts/b1.ps1", "# upstream blocked\n", msg="blocked upstream")
    out = world.sync("bob")
    assert out.returncode == 0 and "operation in progress" in out.text
    assert (r / "bob/scripts/b1.ps1").read_text() != "# upstream blocked\n"


def test_fr11873_dirty_rebase_left_alone(world):
    """FR #11873: dirty mid-rebase work is not auto-quit."""
    r = world.root("bob")
    assert world.sync("bob").returncode == 0
    plant_stale_rebase_install(r)
    write(r / "bob/scripts/b1.ps1", "# dirty conflict work\n")
    world.upstream("bob/scripts/b1.ps1", "# upstream dirty\n", msg="dirty upstream")
    out = world.sync("bob")
    assert out.returncode == 0 and "operation in progress" in out.text
    assert (r / "bob/scripts/b1.ps1").read_text() == "# dirty conflict work\n"


# ---------------------------------------------------------------- wiring / docs
def _t(rel):
    return (REPO / rel).read_text(encoding="utf-8-sig")


@pytest.mark.parametrize("rel,prod", [("bob/scripts/Start-Bob.ps1", "bob"), ("jeeves/scripts/Start-Jeeves.ps1", "jeeves"), ("airc/scripts/Start-AircConsole.ps1", "airc")])
def test_start_scripts_ff_first_then_release_check_and_honour_opt_out(rel, prod):
    t = _t(rel)
    assert f"& $sync -Product {prod}" in t
    assert "BOBIVERSE_REPO -and" not in t                      # no longer an opt-in: every start tries the work tree
    assert "BOBIVERSE_NO_UPDATE" in t
    assert t.index("& $sync") < t.index("& $updater")   # dev path first, release path second


def test_sync_script_precedence_and_safety_contract():
    t = _t("common/scripts/Sync-BobiverseFromRepo.ps1")
    assert "Sync-BobiverseWorkTree" in t and "BOBIVERSE_REPO" in t
    c = _t("common/scripts/Bobiverse-Common.ps1")
    assert "--ff-only" in c and "sparse-checkout" in c and "'--no-cone'" in c
    sync_fn = c.split("function Sync-BobiverseWorkTree")[1].split("function Test-BobiverseSplitRepo")[0]
    assert "rev-parse" in sync_fn and "--verify" in sync_fn and "MERGE_HEAD" in sync_fn
    assert "worktree-rebase-quit" in sync_fn and "FR #11873" in sync_fn
    assert "Join-Path $root \".git\\$m\"" not in sync_fn
    assert "Join-Path $root '.git\\$m'" not in sync_fn
    for forbidden in ("reset --hard", "'reset'", "'stash'", "'clean'", "checkout', '-f'", "'--force'"):
        assert forbidden not in c.split("function Sync-BobiverseWorkTree")[1].split("function Test-BobiverseSplitRepo")[0], forbidden


def test_docs_describe_the_work_tree_and_opt_out():
    for rel in ("README.md", "bob/AGENTS.md", "jeeves/AGENTS.md", "airc/AGENTS.md", "common/.grok/skills/bobiverse-fleet-ops/SKILL.md"):
        t = _t(rel)
        assert "work tree" in t.lower() or "worktree" in t.lower(), rel
        assert "BOBIVERSE_NO_UPDATE" in t, rel

def test_tray_runtime_dirs_follow_the_work_tree(world):
    """The tray runs from tools\\ src\\ assets\\ (not third_party\\bob-tray): a work-tree ff must refresh those too, but never VERSION."""
    r = world.root("bob")
    write(r / "src/VERSION", "0.1.19\n")
    assert world.sync("bob").returncode == 0
    assert (r / "tools/Watch-BobTray.ps1").read_text() == "# tray v1\n"
    assert (r / "src/BobBridge.psm1").read_text() == "# bridge v1\n"
    assert (r / "assets/icon.txt").is_file()
    assert (r / "src/VERSION").read_text().strip() == "0.1.19"           # the product VERSION is never replaced by the tray's
    world.upstream("bob/tray/tools/Watch-BobTray.ps1", "# tray v2\n")
    assert world.sync("bob").returncode == 0
    assert (r / "tools/Watch-BobTray.ps1").read_text() == "# tray v2\n"


def test_fr269_scripts_recompose_ignores_older_source_mtime(world):
    """FR #269: after ff, flat scripts/ must refresh even when git mtimes are older than the flat copy."""
    r = world.root("bob")
    seed_install(r)
    assert world.sync("bob").returncode == 0
    flat = r / "scripts" / "c1.ps1"
    assert flat.is_file()
    # Make the flat copy look newer than the tracked common script (simulates post-compose vs git checkout mtime).
    future = time.time() + 86400
    os.utime(flat, (future, future))
    world.upstream("common/scripts/c1.ps1", "# common 1 FR269\n", msg="fr269")
    # Also stamp the tracked file in the install worktree older after sync would ff — sync itself does ff+compose.
    out = world.sync("bob")
    assert out.returncode == 0, out.text
    assert (r / "common/scripts/c1.ps1").read_text() == "# common 1 FR269\n"
    assert flat.read_text() == "# common 1 FR269\n", "flat scripts must refresh without /XO"
    assert "forced, no /XO" in out.text


def test_fr269_compose_only_refreshes_flat_without_fetch(world):
    """FR #269: -ComposeOnly recomposes flat scripts from the current tree (no service restart)."""
    r = world.root("bob")
    seed_install(r)
    assert world.sync("bob").returncode == 0
    # Simulate manual edit to tracked common script without pushing (operator ff already done).
    write(r / "common/scripts/c1.ps1", "# common composed locally\n")
    future = time.time() + 86400
    os.utime(r / "scripts" / "c1.ps1", (future, future))
    env = {k: v for k, v in os.environ.items() if k not in ("BOBIVERSE_REPO", "BOBIVERSE_NO_UPDATE", "BOB_AI_ROOT", "BOBIVERSE_REMOTE")}
    env["BOB_AI_ROOT"] = str(world.ai)
    env["BOBIVERSE_REMOTE"] = str(world.bare)
    proc = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(SYNC),
            "-Product",
            "bob",
            "-InstallRoot",
            str(r),
            "-ComposeOnly",
        ],
        capture_output=True,
        text=True,
        timeout=120,
        env=env,
    )
    text = proc.stdout + proc.stderr
    assert proc.returncode == 0, text
    assert "compose-only" in text.lower()
    assert (r / "scripts/c1.ps1").read_text() == "# common composed locally\n"


def test_fr269_sync_script_documents_compose_only_and_no_xo_scripts():
    t = SYNC.read_text(encoding="utf-8")
    assert "ComposeOnly" in t
    assert "FR #269" in t
    assert "forced, no /XO" in t or "never /XO on scripts" in t

def test_fr269_third_party_still_uses_xo_in_script():
    """Regression: only scripts/ drop /XO; third_party and mirrors keep it."""
    t = SYNC.read_text(encoding="utf-8")
    # scripts branch must not pass /XO
    assert "if ($d -eq 'scripts')" in t
    assert "/XO" in t  # still used for third_party / mirrors / skills / docs
    # Ensure the scripts arm omits /XO in its robocopy arg list construction
    assert "never /XO on scripts" in t or "no /XO" in t


def test_fr269_post_install_documents_compose_only():
    from repo_layout import ROOT
    doc = (ROOT / "docs" / "post-install.md").read_text(encoding="utf-8")
    assert "ComposeOnly" in doc
    assert "FR #269" in doc
