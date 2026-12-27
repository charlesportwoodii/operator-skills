"""Where sidekick state lives, and how a repo maps to its checkpoint store."""
import hashlib
import os
import subprocess
from pathlib import Path


def state_root() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    root = Path(base) / "sidekick"
    root.mkdir(parents=True, exist_ok=True)
    return root


# Variables that move git to another repo, index or object store. Removed from the
# env of every git call, so the repo's own .git is never written. GIT_CEILING_DIRECTORIES stays.
_GIT_LOCATION_VARS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
                      "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_COMMON_DIR", "GIT_NAMESPACE")


def git_env(extra: dict | None = None) -> dict:
    env = {k: v for k, v in os.environ.items() if k.upper() not in _GIT_LOCATION_VARS}
    if extra:
        env.update(extra)
    return env


def _git(cwd: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True,
                       env=git_env())
    if r.returncode != 0:
        raise SystemExit(f"not a git repo: {cwd}\n{r.stderr.strip()}")
    return r.stdout.strip()


def repo_root(start: Path) -> Path:
    return Path(_git(start, "rev-parse", "--show-toplevel")).resolve()


def plan_repo(plan_path: Path) -> Path:
    """The repo a plan belongs to. A plan reached through a linked folder (a repo's docs/
    pointing into another git repo) belongs to the repo in the current folder, not to the
    repo the link points into."""
    own = repo_root(plan_path.parent)
    try:
        here = repo_root(Path.cwd())
    except SystemExit:
        return own
    if here == own:
        return own
    target = plan_path.resolve()
    for child in here.iterdir():
        try:
            linked = child.resolve()
        except OSError:
            continue
        if linked != child.absolute() and target.is_relative_to(linked):
            return here
    return own


def common_dir(repo: Path) -> Path:
    """The main repo's git dir. For a worktree, .git is a file; this follows it."""
    p = Path(_git(repo, "rev-parse", "--git-common-dir"))
    return (p if p.is_absolute() else repo / p).resolve()


def store_for(repo: Path) -> Path:
    key = hashlib.sha1(str(repo.resolve()).lower().encode("utf-8")).hexdigest()[:8]
    return state_root() / "checkpoints" / f"{repo.name}-{key}.git"
