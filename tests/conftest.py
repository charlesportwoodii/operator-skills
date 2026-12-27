"""Shared fixtures.

tmp_repo: a git repo in a temp folder whose path contains a space. Its fixture
commit uses a throwaway identity, never the operator's.
state_root: points LOCALAPPDATA at a temp folder so no test touches the real
%LOCALAPPDATA%/sidekick.
"""
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "hooks"))

FIXTURE_GIT = [
    "git",
    "-c", "user.name=fixture",
    "-c", "user.email=fixture@localhost",
    "-c", "commit.gpgsign=false",
    "-c", "core.autocrlf=false",
]


def git(repo: Path, *args: str) -> str:
    out = subprocess.run(
        [*FIXTURE_GIT, "-C", str(repo), *args],
        check=True, capture_output=True, text=True,
    )
    return out.stdout


@pytest.fixture
def state_root(tmp_path, monkeypatch) -> Path:
    root = tmp_path / "local app data"
    root.mkdir()
    monkeypatch.setenv("LOCALAPPDATA", str(root))
    return root / "sidekick"


@pytest.fixture
def tmp_repo(tmp_path) -> Path:
    repo = tmp_path / "my repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    (repo / ".gitignore").write_text("target/\n", newline="\n")
    (repo / "a.txt").write_text("one\n", newline="\n")
    (repo / "b.txt").write_text("two\n", newline="\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "fixture")
    return repo
