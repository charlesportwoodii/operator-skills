"""streams: operator-made worktrees (spec 7.8)."""
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import ROOT, git

SCRIPT = ROOT / "scripts" / "streams.py"


def streams(repo: Path, *args: str, check=True, env_extra=None) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env.pop("PATH_SCCACHE", None)
    if env_extra:
        env.update(env_extra)
    r = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=repo,
                       capture_output=True, text=True, env=env)
    if check and r.returncode != 0:
        raise AssertionError(f"streams {args} failed: {r.stdout}\n{r.stderr}")
    return r


def stream_dir(repo: Path, name: str) -> Path:
    return repo.parent / f"{repo.name}.streams" / name


def branches(repo: Path) -> list[str]:
    return git(repo, "branch", "--format=%(refname:short)").split()


def status(folder: Path) -> str:
    """Plain git status with the user's own config (the fixture helper forces autocrlf off)."""
    return subprocess.run(["git", "-C", str(folder), "status", "--porcelain"], check=True,
                          capture_output=True, text=True).stdout


def write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, newline="\n")


@pytest.fixture
def env(state_root, tmp_repo):
    return tmp_repo


def test_new_makes_worktree_on_branch(env):
    r = streams(env, "new", "s1", "--branch", "feat-s1")
    d = stream_dir(env, "s1")
    assert d.is_dir() and (d / "a.txt").exists()
    assert git(d, "rev-parse", "--abbrev-ref", "HEAD").strip() == "feat-s1"
    assert status(d) == ""
    assert "feat-s1" in r.stdout
    assert git(env, "log", "--oneline").count("\n") == 1  # no commit made


def test_new_copies_plan_and_spec(env):
    write(env / "plans" / "p.md", "plan\r\n")
    write(env / "specs" / "s.md", "spec\n")
    streams(env, "new", "s1", "--branch", "b1", "--plan", str(env / "plans" / "p.md"),
            "--spec", str(env / "specs" / "s.md"))
    d = stream_dir(env, "s1")
    assert (d / "docs/superpowers/plans/p.md").read_bytes() == b"plan\r\n"
    assert (d / "docs/superpowers/specs/s.md").read_bytes() == b"spec\n"


def test_new_without_plan_copies_nothing(env):
    streams(env, "new", "s1", "--branch", "b1")
    assert not (stream_dir(env, "s1") / "docs").exists()


def test_new_refuses_existing_folder(env):
    streams(env, "new", "s1", "--branch", "b1")
    r = streams(env, "new", "s1", "--branch", "b2", check=False)
    assert r.returncode != 0 and "exists" in r.stderr
    assert "b2" not in branches(env)


def test_new_refuses_existing_branch(env):
    r = streams(env, "new", "s1", "--branch", "main", check=False)
    assert r.returncode != 0 and "branch" in r.stderr
    assert not stream_dir(env, "s1").exists()


def test_new_rejects_bad_name(env):
    for bad in ("../x", "a/b", ".."):
        assert streams(env, "new", bad, "--branch", "bx", check=False).returncode != 0


def test_rust_repo_gets_parent_config_and_clean_status(env):
    write(env / "Cargo.toml", "[package]\nname='x'\n")
    git(env, "add", "-A")
    git(env, "commit", "-q", "-m", "cargo")
    r = streams(env, "new", "s1", "--branch", "b1", env_extra={"PATH": os.environ["PATH"]})
    cfg = env.parent / f"{env.name}.streams" / ".cargo" / "config.toml"
    text = cfg.read_text()
    assert '[profile.dev]' in text and 'debug = "line-tables-only"' in text
    assert str(cfg).split(os.sep)[-1] in r.stdout.replace("\\", "/") or "config.toml" in r.stdout
    assert status(stream_dir(env, "s1")) == ""


def test_rust_sccache_line_when_on_path(env, tmp_path):
    write(env / "Cargo.toml", "[package]\nname='x'\n")
    git(env, "add", "-A")
    git(env, "commit", "-q", "-m", "cargo")
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / "sccache.exe").write_bytes(b"")
    (fake / "sccache").write_bytes(b"")
    os.chmod(fake / "sccache", 0o755)
    streams(env, "new", "s1", "--branch", "b1",
            env_extra={"PATH": str(fake) + os.pathsep + os.environ["PATH"]})
    cfg = env.parent / f"{env.name}.streams" / ".cargo" / "config.toml"
    assert 'rustc-wrapper = "sccache"' in cfg.read_text()


def test_rust_config_not_overwritten(env):
    write(env / "Cargo.toml", "[package]\nname='x'\n")
    git(env, "add", "-A")
    git(env, "commit", "-q", "-m", "cargo")
    cfg = env.parent / f"{env.name}.streams" / ".cargo" / "config.toml"
    write(cfg, "# mine\n")
    r = streams(env, "new", "s1", "--branch", "b1")
    assert cfg.read_text() == "# mine\n"
    assert "kept" in r.stdout or "exists" in r.stdout


def test_non_rust_repo_writes_no_config(env):
    streams(env, "new", "s1", "--branch", "b1")
    assert not (env.parent / f"{env.name}.streams" / ".cargo").exists()


def test_list_shows_name_branch_size(env):
    streams(env, "new", "s1", "--branch", "feat-one")
    streams(env, "new", "s2", "--branch", "feat-two")
    (stream_dir(env, "s2") / "target").mkdir()
    (stream_dir(env, "s2") / "target" / "big.bin").write_bytes(b"x" * (3 * 1024 * 1024))
    out = streams(env, "list").stdout
    lines = {l.split()[0]: l for l in out.splitlines() if l.strip()}
    assert "feat-one" in lines["s1"] and "feat-two" in lines["s2"]
    mb = float(lines["s2"].split()[-2])
    assert 3.0 <= mb < 3.5
    assert lines["s2"].split()[-1] == "MB"
    assert float(lines["s1"].split()[-2]) < 0.5


def test_list_empty(env):
    r = streams(env, "list")
    assert r.returncode == 0


def test_end_refuses_dirty_tree(env):
    streams(env, "new", "s1", "--branch", "b1")
    d = stream_dir(env, "s1")
    (d / "a.txt").write_text("changed\n", newline="\n")
    r = streams(env, "end", "s1", check=False)
    assert r.returncode != 0 and d.exists()


def test_end_refuses_untracked_file(env):
    streams(env, "new", "s1", "--branch", "b1")
    d = stream_dir(env, "s1")
    write(d / "new.txt", "x\n")
    r = streams(env, "end", "s1", check=False)
    assert r.returncode != 0 and d.exists() and "new.txt" in (r.stdout + r.stderr)


def test_end_removes_folder_mirrors_plans_keeps_branch(env, state_root):
    write(env / "plans" / "p.md", "plan\n")
    streams(env, "new", "s1", "--branch", "b1", "--plan", str(env / "plans" / "p.md"))
    d = stream_dir(env, "s1")
    write(d / "docs/superpowers/plans/p.md", "plan edited\n")
    write(d / "docs/superpowers/specs/new-spec.md", "spec\n")
    (d / "target").mkdir()
    (d / "target" / "out.bin").write_bytes(b"x")
    os.chmod(d / "target" / "out.bin", stat.S_IREAD)
    r = streams(env, "end", "s1")
    assert not d.exists()
    assert (env / "docs/superpowers/plans/p.md").read_text() == "plan edited\n"
    assert (env / "docs/superpowers/specs/new-spec.md").read_text() == "spec\n"
    assert "b1" in branches(env)
    assert str(d.resolve()).lower().replace("\\", "/") not in git(env, "worktree", "list").lower().replace("\\", "/")
    assert "mirrored" in r.stdout


def test_end_deletes_checkpoint_store(env, state_root):
    streams(env, "new", "s1", "--branch", "b1")
    d = stream_dir(env, "s1")
    cp = ROOT / "scripts" / "checkpoint.py"
    subprocess.run([sys.executable, str(cp), "save", "x"], cwd=d, check=True,
                   capture_output=True, text=True)
    stores = list((state_root / "checkpoints").glob("*.git"))
    assert len(stores) == 1
    streams(env, "end", "s1")
    assert not stores[0].exists()


def test_end_does_not_touch_main_repo_store(env, state_root):
    cp = ROOT / "scripts" / "checkpoint.py"
    subprocess.run([sys.executable, str(cp), "save", "main"], cwd=env, check=True,
                   capture_output=True, text=True)
    streams(env, "new", "s1", "--branch", "b1")
    streams(env, "end", "s1")
    assert len(list((state_root / "checkpoints").glob("*.git"))) == 1


def test_end_refuses_unmerged_commits_without_force(env):
    streams(env, "new", "s1", "--branch", "b1")
    d = stream_dir(env, "s1")
    write(d / "c.txt", "c\n")
    git(d, "add", "c.txt")
    git(d, "commit", "-q", "-m", "work")
    r = streams(env, "end", "s1", check=False)
    assert r.returncode != 0 and d.exists()
    assert "1" in r.stderr + r.stdout and "unmerged" in (r.stderr + r.stdout)
    r = streams(env, "end", "s1", "--force")
    assert not d.exists()
    assert "b1" in branches(env)


def test_end_allows_merged_commits(env):
    streams(env, "new", "s1", "--branch", "b1")
    d = stream_dir(env, "s1")
    write(d / "c.txt", "c\n")
    git(d, "add", "c.txt")
    git(d, "commit", "-q", "-m", "work")
    git(env, "merge", "-q", "b1")
    streams(env, "end", "s1")
    assert not d.exists() and "b1" in branches(env)


def test_end_unknown_stream(env):
    r = streams(env, "end", "nope", check=False)
    assert r.returncode != 0


def test_stream_adds_nothing_to_main_status(env):
    streams(env, "new", "s1", "--branch", "b1")
    assert git(env, "status", "--porcelain") == ""


# ---- phase 2 fix round ----

def exclude(repo: Path, line: str):
    """Ignore a pattern for the repo and all its worktrees without a commit."""
    with open(repo / ".git" / "info" / "exclude", "a", newline="\n") as f:
        f.write(line + "\n")


def commit_file(repo: Path, rel: str, text: str):
    write(repo / rel, text)
    git(repo, "add", "-f", rel)
    git(repo, "commit", "-q", "-m", "add " + rel)


def test_end_refuses_ignored_entries_that_are_not_build_output(env):
    exclude(env, "notes.local")
    streams(env, "new", "s1", "--branch", "b1")
    d = stream_dir(env, "s1")
    write(d / "notes.local", "keep me\n")
    r = streams(env, "end", "s1", check=False)
    assert r.returncode != 0 and d.exists()
    assert "notes.local" in r.stdout + r.stderr
    r = streams(env, "end", "s1", "--force")
    assert not d.exists()


def test_end_allows_nested_build_output(env):
    streams(env, "new", "s1", "--branch", "b1")
    d = stream_dir(env, "s1")
    (d / "sub" / "target").mkdir(parents=True)
    (d / "sub" / "target" / "x.bin").write_bytes(b"x")
    (d / "target").mkdir()
    (d / "target" / "y.bin").write_bytes(b"y")
    streams(env, "end", "s1")
    assert not d.exists()


def test_end_mirrors_findings(env):
    streams(env, "new", "s1", "--branch", "b1")
    d = stream_dir(env, "s1")
    write(d / "docs/findings/task/report.md", "found\n")
    streams(env, "end", "s1")
    assert (env / "docs/findings/task/report.md").read_text() == "found\n"


def test_end_does_not_overwrite_main_file_changed_since_new(env, state_root):
    commit_file(env, "docs/superpowers/plans/p.md", "v1\n")
    streams(env, "new", "s1", "--branch", "b1")
    assert list((state_root / "streams").glob("*.json"))
    d = stream_dir(env, "s1")
    write(d / "docs/superpowers/plans/p.md", "stream edit\n")
    write(env / "docs/superpowers/plans/p.md", "main edit\n")
    r = streams(env, "end", "s1")
    assert (env / "docs/superpowers/plans/p.md").read_text() == "main edit\n"
    assert (env / "docs/superpowers/plans/p.from-stream.md").read_text() == "stream edit\n"
    assert "p.from-stream.md" in r.stdout + r.stderr
    assert "warn" in (r.stdout + r.stderr).lower()
    assert not list((state_root / "streams").glob("*.json"))


def test_end_overwrites_main_file_when_main_unchanged(env):
    commit_file(env, "docs/superpowers/plans/p.md", "v1\n")
    streams(env, "new", "s1", "--branch", "b1")
    write(stream_dir(env, "s1") / "docs/superpowers/plans/p.md", "stream edit\n")
    streams(env, "end", "s1")
    assert (env / "docs/superpowers/plans/p.md").read_text() == "stream edit\n"
    assert not (env / "docs/superpowers/plans/p.from-stream.md").exists()


def test_end_keeps_newer_main_file_when_stream_did_not_edit(env):
    commit_file(env, "docs/superpowers/specs/s.md", "v1\n")
    streams(env, "new", "s1", "--branch", "b1")
    write(env / "docs/superpowers/specs/s.md", "main v2\n")
    streams(env, "end", "s1")
    assert (env / "docs/superpowers/specs/s.md").read_text() == "main v2\n"
    assert not (env / "docs/superpowers/specs/s.from-stream.md").exists()


def test_end_refuses_folder_that_is_not_a_worktree(env):
    fake = env.parent / f"{env.name}.streams" / "fake"
    write(fake / "f.txt", "x\n")
    r = streams(env, "end", "fake", check=False)
    assert r.returncode != 0 and "not a worktree" in r.stderr
    assert (fake / "f.txt").exists()


def test_end_refuses_locked_worktree(env):
    streams(env, "new", "s1", "--branch", "b1")
    d = stream_dir(env, "s1")
    git(env, "worktree", "lock", str(d))
    r = streams(env, "end", "s1", check=False)
    assert r.returncode != 0 and d.exists() and "locked" in r.stderr


def test_end_refuses_when_cwd_is_inside_stream(env):
    streams(env, "new", "s1", "--branch", "b1")
    d = stream_dir(env, "s1")
    r = streams(d, "end", "s1", check=False)
    assert r.returncode != 0 and d.exists() and "inside" in r.stderr


def test_end_dirty_error_skips_plan_files_but_lists_others(env):
    streams(env, "new", "s1", "--branch", "b1")
    d = stream_dir(env, "s1")
    write(d / "docs/superpowers/plans/p.md", "p\n")
    write(d / "other.txt", "o\n")
    r = streams(env, "end", "s1", check=False)
    assert r.returncode != 0
    assert "other.txt" in r.stderr and "p.md" not in r.stderr


def test_list_skips_links(env, tmp_path):
    streams(env, "new", "s1", "--branch", "b1")
    root = env.parent / f"{env.name}.streams"
    target = tmp_path / "elsewhere"
    target.mkdir()
    link = root / "linked"
    try:
        os.symlink(target, link, target_is_directory=True)
    except OSError:
        r = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)],
                           capture_output=True, text=True)
        if r.returncode != 0:
            pytest.skip("cannot make a link here")
    out = streams(env, "list").stdout
    assert "s1" in out and "linked" not in out


# ---- phase 2 fix 2 ----

def test_end_never_replaces_existing_findings_file(env):
    commit_file(env, "docs/findings/p/ledger.md", "1\n2\n3\n4\n")
    streams(env, "new", "s1", "--branch", "b1")
    write(stream_dir(env, "s1") / "docs/findings/p/ledger.md", "a\nb\n")
    r = streams(env, "end", "s1")
    assert (env / "docs/findings/p/ledger.md").read_text() == "1\n2\n3\n4\n"
    assert (env / "docs/findings/p/ledger.from-stream.md").read_text() == "a\nb\n"
    assert "WARNING" in r.stdout and "ledger.from-stream.md" in r.stdout


def test_end_ignored_top_level_out_is_removed_and_named(env):
    exclude(env, "out/")
    streams(env, "new", "s1", "--branch", "b1")
    d = stream_dir(env, "s1")
    (d / "out").mkdir()
    (d / "out" / "x.bin").write_bytes(b"x")
    r = streams(env, "end", "s1")
    assert not d.exists()
    assert any("out" in ln and "build output" in ln for ln in r.stdout.splitlines())


def test_end_ignored_nested_out_blocks_without_force(env):
    exclude(env, "out/")
    streams(env, "new", "s1", "--branch", "b1")
    d = stream_dir(env, "s1")
    (d / "src" / "out").mkdir(parents=True)
    (d / "src" / "out" / "x.bin").write_bytes(b"x")
    r = streams(env, "end", "s1", check=False)
    assert r.returncode != 0 and d.exists() and "src/out" in r.stderr
    streams(env, "end", "s1", "--force")
    assert not d.exists()


def test_end_names_nested_target_folder(env):
    streams(env, "new", "s1", "--branch", "b1")
    d = stream_dir(env, "s1")
    (d / "sub" / "target").mkdir(parents=True)
    (d / "sub" / "target" / "x.bin").write_bytes(b"x")
    r = streams(env, "end", "s1")
    assert "sub/target" in r.stdout
