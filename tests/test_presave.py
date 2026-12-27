"""Checkpoint before a git command that throws away working-tree changes (spec 7.2)."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import pretool_shell
from oplib_hook import split_commands
from checks import presave

ENTRY = Path(__file__).resolve().parent.parent / "hooks" / "pretool_shell.py"
CHECKPOINT = Path(__file__).resolve().parent.parent / "scripts" / "checkpoint.py"


def found(cmd, cwd):
    return presave.targets(split_commands(cmd), cwd)


@pytest.mark.parametrize("cmd,label", [
    ("git reset --hard", "before-git-reset"),
    ("git reset --keep HEAD~1", "before-git-reset"),
    ("git checkout -- a.txt", "before-git-checkout"),
    ("git checkout .", "before-git-checkout"),
    ("git checkout a.txt", "before-git-checkout"),
    ("git checkout main -- a.txt", "before-git-checkout"),
    ("git checkout -f main", "before-git-checkout"),
    ("git checkout --theirs a.txt", "before-git-checkout"),
    ("git switch --discard-changes main", "before-git-switch"),
    ("git switch -f main", "before-git-switch"),
    ("git restore a.txt", "before-git-restore"),
    ("git restore --staged --worktree a.txt", "before-git-restore"),
    ("git restore -SW a.txt", "before-git-restore"),
    ("git clean -fd", "before-git-clean"),
    ("git clean --force", "before-git-clean"),
    ("git stash drop", "before-git-stash"),
    ("git stash clear", "before-git-stash"),
    ("git rm -f a.txt", "before-git-rm"),
    ("git rm -rf src", "before-git-rm"),
    ("git merge --abort", "before-git-merge"),
])
def test_wipes_save(cmd, label, tmp_repo):
    assert found(cmd, tmp_repo) == [(tmp_repo, label)]


@pytest.mark.parametrize("cmd", [
    "git checkout main", "git checkout -b new", "git switch other", "git switch -c new",
    "git restore --staged a.txt", "git restore -S a.txt", "git reset", "git reset a.txt",
    "git reset --soft HEAD~1", "git clean -n", "git clean -fn", "git clean --dry-run -f",
    "git stash", "git stash pop", "git rm a.txt", "git status", "git rebase main",
    "git worktree remove ../w", "ls", 'echo "git reset --hard"',
])
def test_safe_commands_do_not_save(cmd, tmp_repo):
    assert found(cmd, tmp_repo) == []


def test_missing_folder_needs_no_save(tmp_path):
    assert found("cd new && git clean -fd", tmp_path) == []


def test_follows_cd_and_dash_c(tmp_path):
    sub = tmp_path / "sub"
    sub.mkdir()
    assert found("cd sub && git reset --hard", tmp_path) == [(sub, "before-git-reset")]
    assert found("git -C sub reset --hard", tmp_path) == [(sub, "before-git-reset")]
    assert found("git --work-tree=sub restore a", tmp_path) == [(sub, "before-git-restore")]
    assert found('bash -c "git -C sub clean -f"', tmp_path) == [(sub, "before-git-clean")]
    assert found("timeout 5 git reset --hard", tmp_path) == [(tmp_path, "before-git-reset")]


def test_one_save_per_folder(tmp_path):
    assert len(found("git reset --hard && git clean -fd", tmp_path)) == 1


def test_worktree_remove_force_saves_that_worktree(tmp_path):
    (tmp_path / "../w").mkdir()
    assert found("git worktree remove --force ../w", tmp_path) == \
        [(tmp_path / "../w", "before-git-worktree")]


def checkpoints(repo):
    r = subprocess.run([sys.executable, str(CHECKPOINT), "list", "--repo", str(repo)],
                       capture_output=True, text=True, env=os.environ)
    return r.stdout


def test_presave_saves_a_real_checkpoint(tmp_repo, state_root):
    (tmp_repo / "a.txt").write_text("edited after the last checkpoint\n", newline="\n")
    data = {"tool_name": "Bash", "tool_input": {"command": "git reset --hard"},
            "cwd": str(tmp_repo)}
    assert pretool_shell.presave("git reset --hard", data) is None
    assert "before-git-reset" in checkpoints(tmp_repo)


def test_presave_denies_when_save_fails(tmp_path, state_root):
    not_repo = tmp_path / "plain folder"
    not_repo.mkdir()
    data = {"tool_name": "Bash", "tool_input": {"command": "git reset --hard"},
            "cwd": str(not_repo)}
    kind, reason = pretool_shell.presave("git reset --hard", data)
    assert kind == "deny"
    assert reason.startswith("Could not save a checkpoint before this command")


def test_presave_crash_lets_command_run(monkeypatch, state_root):
    def boom(*a):
        raise RuntimeError("boom")
    monkeypatch.setattr(presave, "targets", boom)
    assert pretool_shell.presave("git reset --hard", {"cwd": "."}) is None


def test_entry_saves_before_reset(tmp_repo, tmp_path):
    env = dict(os.environ, LOCALAPPDATA=str(tmp_path / "lad"))
    payload = {"tool_name": "Bash", "tool_input": {"command": "git reset --hard"},
               "session_id": "s1", "permission_mode": "auto", "cwd": str(tmp_repo)}
    p = subprocess.run([sys.executable, str(ENTRY)], input=json.dumps(payload),
                       capture_output=True, text=True, env=env)
    assert p.returncode == 0, p.stderr
    assert p.stdout.strip() == ""  # allowed
    r = subprocess.run([sys.executable, str(CHECKPOINT), "list", "--repo", str(tmp_repo)],
                       capture_output=True, text=True, env=env)
    assert "before-git-reset" in r.stdout


def test_entry_never_skips_save(tmp_repo, tmp_path):
    env = dict(os.environ, LOCALAPPDATA=str(tmp_path / "lad"))
    payload = {"tool_name": "Bash", "tool_input": {"command": "git reset --hard && git push"},
               "session_id": "s1", "cwd": str(tmp_repo)}
    p = subprocess.run([sys.executable, str(ENTRY)], input=json.dumps(payload),
                       capture_output=True, text=True, env=env)
    assert json.loads(p.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert not (tmp_path / "lad" / "sidekick" / "checkpoints").exists()
