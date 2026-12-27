"""checkpoint: private snapshots in a store outside the repo (spec 7.3)."""
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from conftest import ROOT, git

SCRIPT = ROOT / "scripts" / "checkpoint.py"


def cp(repo: Path, *args: str, env_extra=None, check=True) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    if env_extra:
        env.update(env_extra)
    r = subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=repo, capture_output=True, text=True, env=env,
    )
    if check and r.returncode != 0:
        raise AssertionError(f"checkpoint {args} failed: {r.stdout}\n{r.stderr}")
    return r


def store_of(state_root: Path) -> Path:
    stores = list((state_root / "checkpoints").glob("*.git"))
    assert len(stores) == 1, stores
    return stores[0]


def sgit(store: Path, *args: str) -> str:
    return subprocess.run(
        ["git", f"--git-dir={store}", *args], check=True, capture_output=True, text=True
    ).stdout


def tree_digest(folder: Path) -> dict:
    out = {}
    for p in sorted(folder.rglob("*")):
        if p.is_file():
            out[str(p.relative_to(folder))] = hashlib.sha1(p.read_bytes()).hexdigest()
    return out


def test_save_then_diff_shows_change(tmp_repo, state_root):
    first = cp(tmp_repo, "save", "start").stdout.strip()
    (tmp_repo / "a.txt").write_text("one\nchanged\n", newline="\n")
    second = cp(tmp_repo, "save", "end").stdout.strip()
    assert len(first) == 12 and len(second) == 12 and first != second
    out = tmp_repo.parent / "review.md"
    printed = cp(tmp_repo, "diff", first, second, "--out", str(out)).stdout.strip()
    assert Path(printed) == out
    body = out.read_text(encoding="utf-8")
    assert "+changed" in body
    assert "a.txt" in body


def test_repo_git_untouched(tmp_repo, state_root):
    before = tree_digest(tmp_repo / ".git")
    cp(tmp_repo, "save", "one")
    (tmp_repo / "c.txt").write_text("new\n")
    cp(tmp_repo, "save", "two")
    assert tree_digest(tmp_repo / ".git") == before
    assert git(tmp_repo, "rev-list", "--count", "HEAD").strip() == "1"


def test_ignored_and_large_files_skipped(tmp_repo, state_root):
    (tmp_repo / "target").mkdir()
    (tmp_repo / "target" / "out.bin").write_bytes(b"x" * 100)
    (tmp_repo / "big.bin").write_bytes(os.urandom(6 * 1024 * 1024))
    (tmp_repo / "recordings").mkdir()
    (tmp_repo / "recordings" / "take1.txt").write_text("data")
    skip = tmp_repo.parent / "skip.txt"
    skip.write_text("recordings/\n")
    cid = cp(tmp_repo, "save", "x", "--skip-file", str(skip)).stdout.strip()
    listed = cp(tmp_repo, "show", cid).stdout
    assert "a.txt" in listed
    assert "target/out.bin" not in listed
    assert "big.bin" not in listed
    assert "recordings/take1.txt" not in listed


def test_file_grown_large_is_dropped(tmp_repo, state_root):
    (tmp_repo / "grow.bin").write_bytes(b"small")
    cp(tmp_repo, "save", "small")
    (tmp_repo / "grow.bin").write_bytes(os.urandom(6 * 1024 * 1024))
    cid = cp(tmp_repo, "save", "big").stdout.strip()
    assert "grow.bin" not in cp(tmp_repo, "show", cid).stdout


def test_outside_task_list(tmp_repo, state_root):
    a = cp(tmp_repo, "save", "start").stdout.strip()
    (tmp_repo / "a.txt").write_text("A\n")
    (tmp_repo / "b.txt").write_text("B\n")
    b = cp(tmp_repo, "save", "end").stdout.strip()
    out = tmp_repo.parent / "r.md"
    cp(tmp_repo, "diff", a, b, "--brief-files", "a.txt", "--out", str(out))
    body = out.read_text(encoding="utf-8")
    section = body.split("## Changed outside this task", 1)[1].split("##", 1)[0]
    assert "b.txt" in section
    assert "a.txt" not in section


def test_store_identity(tmp_repo, state_root, tmp_path):
    hostile = tmp_path / "global.gitconfig"
    hostile.write_text("[user]\n\tname = Real Person\n\temail = real@example.com\n"
                       "[commit]\n\tgpgsign = true\n")
    cp(tmp_repo, "save", "x", env_extra={"GIT_CONFIG_GLOBAL": str(hostile)})
    store = store_of(state_root)
    line = sgit(store, "log", "-1", "--format=%an|%ae|%cn|%ce|%G?").strip()
    assert line == ("sidekick-checkpoint|checkpoint@localhost|"
                    "sidekick-checkpoint|checkpoint@localhost|N")


def test_worktree_git_file(tmp_repo, state_root, tmp_path):
    exclude = tmp_repo / ".git" / "info" / "exclude"
    exclude.parent.mkdir(exist_ok=True)
    exclude.write_text("secret.txt\n")
    wt = tmp_path / "my repo.streams" / "s1"
    git(tmp_repo, "worktree", "add", "-q", "-b", "s1", str(wt))
    (wt / "secret.txt").write_text("hide")
    (wt / "shown.txt").write_text("show")
    cid = cp(wt, "save", "wt").stdout.strip()
    listed = cp(wt, "show", cid).stdout
    assert "shown.txt" in listed and "secret.txt" not in listed
    alt = (store_of(state_root) / "objects" / "info" / "alternates").read_text().strip()
    assert Path(alt).resolve() == (tmp_repo / ".git" / "objects").resolve()


def test_restore_needs_operator_and_saves_first(tmp_repo, state_root):
    first = cp(tmp_repo, "save", "good").stdout.strip()
    (tmp_repo / "a.txt").write_text("broken\n")
    refused = cp(tmp_repo, "restore", first, "a.txt", check=False)
    assert refused.returncode != 0
    assert (tmp_repo / "a.txt").read_text() == "broken\n"
    cp(tmp_repo, "restore", first, "a.txt", env_extra={"SIDEKICK_RESTORE": "1"})
    assert (tmp_repo / "a.txt").read_text().replace("\r\n", "\n") == "one\n"
    labels = cp(tmp_repo, "list").stdout
    assert "before-restore" in labels


def test_prune(tmp_repo, state_root):
    cp(tmp_repo, "save", "x")
    store = store_of(state_root)
    meta = store / "meta.json"

    def set_done(days_ago: float):
        data = json.loads(meta.read_text())
        data["done_at"] = time.time() - days_ago * 86400
        meta.write_text(json.dumps(data))

    set_done(13)
    cp(tmp_repo, "prune")
    assert store.exists()
    set_done(15)
    cp(tmp_repo, "prune")
    assert not store.exists()


def test_mark_done_sets_done_at(tmp_repo, state_root):
    cp(tmp_repo, "save", "x")
    cp(tmp_repo, "mark-done")
    data = json.loads((store_of(state_root) / "meta.json").read_text())
    assert data["done_at"] > time.time() - 60


def test_borrows_repo_objects(tmp_repo, state_root):
    for i in range(200):
        (tmp_repo / f"f{i:03}.txt").write_text(
            "".join(f"line {i} {j} {hashlib.sha1(f'{i}-{j}'.encode()).hexdigest()}\n"
                    for j in range(80)), newline="\n")
    git(tmp_repo, "add", "-A")
    git(tmp_repo, "commit", "-q", "-m", "many")
    (tmp_repo / "f007.txt").write_text("changed\n", newline="\n")
    cp(tmp_repo, "save", "x")
    store = store_of(state_root)
    work = sum(p.stat().st_size for p in tmp_repo.glob("f*.txt"))
    stored = sum(p.stat().st_size for p in (store / "objects").rglob("*") if p.is_file())
    assert stored < work * 0.05, (stored, work)


def loose_path(repo: Path, sha: str) -> Path:
    return repo / ".git" / "objects" / sha[:2] / sha[2:]


def test_missing_borrowed_object(tmp_repo, state_root):
    a_blob = git(tmp_repo, "rev-parse", "HEAD:a.txt").strip()
    b_blob = git(tmp_repo, "rev-parse", "HEAD:b.txt").strip()
    old = cp(tmp_repo, "save", "old").stdout.strip()
    (tmp_repo / "b.txt").write_text("two changed\n", newline="\n")
    cp(tmp_repo, "save", "mid")
    # Simulate a history rewrite plus gc in the operator's repo.
    for sha in (a_blob, b_blob):
        f = loose_path(tmp_repo, sha)
        os.chmod(f, 0o666)  # git makes loose objects read-only
        f.unlink()
    # a.txt is unchanged in the work tree, so save can copy it back into the store.
    r = cp(tmp_repo, "save", "after-gc")
    assert "repaired" in (r.stderr + r.stdout).lower()
    shown = cp(tmp_repo, "show", old).stdout
    missing = [ln for ln in shown.splitlines() if ln.startswith("missing")]
    assert any("b.txt" in ln for ln in missing)
    assert not any("a.txt" in ln for ln in missing)


# --- Phase 1 fix round -------------------------------------------------------

def many_files(repo: Path, crlf: bool = False, count: int = 200):
    nl = "\r\n" if crlf else "\n"
    for i in range(count):
        text = "".join(f"line {i} {j} {hashlib.sha1(f'{i}-{j}'.encode()).hexdigest()}{nl}"
                       for j in range(80))
        (repo / f"f{i:03}.txt").write_bytes(text.encode())


def raw_git(repo: Path, *args: str) -> str:
    """git with the fixture identity but no core.autocrlf override."""
    cmd = ["git", "-c", "user.name=fixture", "-c", "user.email=fixture@localhost",
           "-c", "commit.gpgsign=false", "-C", str(repo), *args]
    return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout


def stored_vs_work(repo: Path, state_root: Path):
    store = store_of(state_root)
    work = sum(p.stat().st_size for p in repo.glob("f*.txt"))
    stored = sum(p.stat().st_size for p in (store / "objects").rglob("*") if p.is_file())
    return stored, work


def test_git_location_env_does_not_write_repo(tmp_repo, state_root):
    (tmp_repo / "new.txt").write_text("fresh\n", newline="\n")
    before = tree_digest(tmp_repo / ".git")
    env = {"GIT_INDEX_FILE": str(tmp_repo / ".git" / "index"),
           "GIT_OBJECT_DIRECTORY": str(tmp_repo / ".git" / "objects"),
           "GIT_DIR": str(tmp_repo / ".git"),
           "GIT_WORK_TREE": str(tmp_repo)}
    cp(tmp_repo, "save", "hostile env", env_extra=env)
    cp(tmp_repo, "save", "again", env_extra=env)
    assert tree_digest(tmp_repo / ".git") == before


def test_save_clears_done_at(tmp_repo, state_root):
    cp(tmp_repo, "save", "x")
    cp(tmp_repo, "mark-done")
    store = store_of(state_root)
    meta = store / "meta.json"
    data = json.loads(meta.read_text())
    data["done_at"] = time.time() - 15 * 86400
    meta.write_text(json.dumps(data))
    cp(tmp_repo, "save", "used again")
    assert "done_at" not in json.loads(meta.read_text())
    cp(tmp_repo, "prune")
    assert store.exists()


def test_unicode_names_through_pipe(tmp_repo, state_root):
    (tmp_repo / "日本語.txt").write_text("x\n", newline="\n")
    env = {k: v for k, v in os.environ.items() if k != "PYTHONIOENCODING"}
    env.pop("PYTHONUTF8", None)

    def run(*args):
        return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=tmp_repo,
                              capture_output=True, env=env)
    saved = run("save", "ラベル")
    assert saved.returncode == 0, saved.stderr
    cid = saved.stdout.decode("utf-8").strip()
    shown = run("show", cid)
    assert shown.returncode == 0, shown.stderr
    assert "日本語.txt" in shown.stdout.decode("utf-8")
    listed = run("list")
    assert listed.returncode == 0, listed.stderr
    assert "ラベル" in listed.stdout.decode("utf-8")


def test_global_hook_does_not_run_on_store_commit(tmp_repo, state_root, tmp_path):
    hooks = tmp_path / "global hooks"
    hooks.mkdir()
    marker = tmp_path / "marker.txt"
    (hooks / "post-commit").write_text(f'#!/bin/sh\necho ran > "{marker.as_posix()}"\n',
                                       newline="\n")
    cfg = tmp_path / "global.gitconfig"
    cfg.write_text(f"[core]\n\thooksPath = {hooks.as_posix()}\n", newline="\n")
    cp(tmp_repo, "save", "x", env_extra={"GIT_CONFIG_GLOBAL": str(cfg)})
    assert not marker.exists()
    # control: the hook does run for a plain commit under the same config
    env = dict(os.environ, GIT_CONFIG_GLOBAL=str(cfg))
    subprocess.run(["git", "-c", "user.name=f", "-c", "user.email=f@l", "-C", str(tmp_repo),
                    "commit", "-q", "--allow-empty", "-m", "ctl"], check=True,
                   capture_output=True, env=env)
    assert marker.exists()


def test_line_ending_settings_follow_repo(tmp_repo, state_root):
    git(tmp_repo, "config", "core.autocrlf", "true")
    git(tmp_repo, "config", "core.eol", "crlf")
    cp(tmp_repo, "save", "one")
    store = store_of(state_root)

    def store_has(key):
        return subprocess.run(["git", f"--git-dir={store}", "config", "--local", "--get", key],
                              capture_output=True, text=True).returncode == 0
    assert store_has("core.autocrlf") and store_has("core.eol")
    git(tmp_repo, "config", "--unset", "core.autocrlf")
    git(tmp_repo, "config", "--unset", "core.eol")
    cp(tmp_repo, "save", "two")
    assert not store_has("core.autocrlf") and not store_has("core.eol")


def test_prune_accepts_repo(tmp_repo, state_root):
    cp(tmp_repo, "save", "x")
    cp(tmp_repo, "prune", "--repo", str(tmp_repo))
    assert store_of(state_root).exists()


def test_skip_file_list_replaced_or_kept(tmp_repo, state_root, tmp_path):
    (tmp_repo / "rec").mkdir()
    (tmp_repo / "rec" / "t.txt").write_text("d")
    skip = tmp_path / "skip.txt"
    skip.write_text("rec/\n")
    cp(tmp_repo, "save", "one", "--skip-file", str(skip))
    cid = cp(tmp_repo, "save", "two").stdout.strip()  # no flag: list kept
    assert "rec/t.txt" not in cp(tmp_repo, "show", cid).stdout
    skip.write_text("keep.txt\n")
    cid = cp(tmp_repo, "save", "three", "--skip-file", str(skip)).stdout.strip()  # replaced
    assert "rec/t.txt" in cp(tmp_repo, "show", cid).stdout
    assert "replaces the stored list of skipped paths" in (ROOT / "scripts" / "checkpoint.py").read_text(
        encoding="utf-8")


def test_restore_saves_broken_content_first(tmp_repo, state_root):
    good = cp(tmp_repo, "save", "good").stdout.strip()
    (tmp_repo / "a.txt").write_text("broken\n", newline="\n")
    cp(tmp_repo, "restore", good, "a.txt", env_extra={"SIDEKICK_RESTORE": "1"})
    store = store_of(state_root)
    before = sgit(store, "log", "--format=%h %s").splitlines()
    sha = next(ln.split()[0] for ln in before if "before-restore" in ln)
    assert sgit(store, "show", f"{sha}:a.txt").replace("\r\n", "\n") == "broken\n"
    shown = cp(tmp_repo, "show", sha).stdout
    assert "ok a.txt" in shown


def test_borrows_packed_objects(tmp_repo, state_root):
    many_files(tmp_repo)
    git(tmp_repo, "add", "-A")
    git(tmp_repo, "commit", "-q", "-m", "many")
    git(tmp_repo, "gc", "-q")
    assert not loose_path(tmp_repo, git(tmp_repo, "rev-parse", "HEAD:f007.txt").strip()).exists()
    (tmp_repo / "f007.txt").write_text("changed\n", newline="\n")
    cp(tmp_repo, "save", "x")
    stored, work = stored_vs_work(tmp_repo, state_root)
    assert stored < work * 0.05, (stored, work)


def test_borrows_with_repo_autocrlf(tmp_repo, state_root):
    git(tmp_repo, "config", "core.autocrlf", "true")
    many_files(tmp_repo, crlf=True)
    raw_git(tmp_repo, "add", "-A")
    raw_git(tmp_repo, "commit", "-q", "-m", "many")
    cp(tmp_repo, "save", "x")
    stored, work = stored_vs_work(tmp_repo, state_root)
    assert stored < work * 0.05, (stored, work)


def test_size_limit_boundary(tmp_repo, state_root):
    limit = 5 * 1024 * 1024
    (tmp_repo / "exact.bin").write_bytes(os.urandom(limit))
    (tmp_repo / "over.bin").write_bytes(os.urandom(limit + 1))
    cid = cp(tmp_repo, "save", "x").stdout.strip()
    shown = cp(tmp_repo, "show", cid).stdout
    assert "exact.bin" in shown and "over.bin" not in shown


def test_names_starting_with_hash_or_bang(tmp_repo, state_root):
    big = os.urandom(6 * 1024 * 1024)
    for name in ("#big.bin", "!big.bin"):
        (tmp_repo / name).write_bytes(big)
    for name in ("#small.txt", "!small.txt"):
        (tmp_repo / name).write_text("s\n", newline="\n")
    cid = cp(tmp_repo, "save", "x").stdout.strip()
    shown = cp(tmp_repo, "show", cid).stdout
    assert "#big.bin" not in shown and "!big.bin" not in shown
    assert "#small.txt" in shown and "!small.txt" in shown
