"""Save a checkpoint before a git command that throws away working-tree changes (spec 7.2).

Checkpoints are taken at task start and task end. Edits made after the last one (by the
operator, another session, or the agent) would be lost to `git reset --hard` and the like,
so the shell hook saves one first, labeled before-git-<subcommand>.

targets(commands, cwd) -> [(folder, label)]: one entry per folder that needs a save.
save(folder, label) -> None on success, or the error text.

Known limits: the folder is followed through `cd`, `-C` and `--work-tree` in the same
command text, not through variables or pushd stacks. `git submodule update --force`,
`git checkout-index -f` and `git read-tree -u --reset` are not seen.
"""
import subprocess
import sys
from pathlib import Path

from oplib_hook import program_name, strip_prefix_ex
from checks.git_tiers import _GIT_VALUE_OPTS, _has, _short_has, _unesc, runner_payload

CHECKPOINT = Path(__file__).resolve().parents[2] / "scripts" / "checkpoint.py"
SAVE_TIMEOUT = 45
CD_WORDS = {"cd", "chdir", "set-location", "sl", "pushd"}


def fail_reason(error: str) -> str:
    return ("Could not save a checkpoint before this command, so it did not run: "
            f"{error.strip()[:300]} Fix the cause, or ask the operator to run it.")


def _split_globals(args: list[str], cwd: Path):
    """(folder git works in, args after the global options)."""
    base, work, i = cwd, None, 0
    while i < len(args) and args[i].startswith("-"):
        a = args[i]
        if a in _GIT_VALUE_OPTS:
            value = args[i + 1] if i + 1 < len(args) else ""
            if a == "-C":
                base = base / value
            elif a == "--work-tree":
                work = value
            i += 2
            continue
        if a.startswith("--work-tree="):
            work = a.split("=", 1)[1]
        elif a.startswith("-C") and not a.startswith("--") and len(a) > 2:
            base = base / a[2:]
        i += 1
    return (base / work if work else base), args[i:]


def _positional(a: list[str]) -> list[str]:
    return [x for x in a if not x.startswith("-")]


def _wipes(sub: str, a: list[str], folder: Path):
    """The folder whose files the command can throw away, or None."""
    force = _has(a, "--force") or _short_has(a, "f")
    if sub == "reset":
        return folder if _has(a, "--hard", "--keep", "--merge") else None
    if sub == "checkout":
        # -- or a path on disk means files are overwritten, not a branch change
        if force or "--" in a or _has(a, "--ours", "--theirs"):
            return folder
        return folder if any((folder / x).exists() for x in _positional(a)) else None
    if sub == "switch":
        return folder if force or _has(a, "--discard-changes") else None
    if sub == "restore":
        staged = _has(a, "--staged") or _short_has(a, "S")
        worktree = _has(a, "--worktree") or _short_has(a, "W")
        return folder if worktree or not staged else None
    if sub == "clean":
        dry = _has(a, "--dry-run") or _short_has(a, "n")
        return folder if force and not dry else None
    if sub == "stash":
        return folder if a and a[0] in ("drop", "clear") else None
    if sub == "rm":
        return folder if force else None
    if sub == "merge":
        return folder if "--abort" in a else None
    if sub == "worktree" and a and a[0] == "remove" and force:
        paths = _positional(a[1:])
        return folder / paths[0] if paths else None
    return None


def targets(commands: list[list[str]], cwd) -> list[tuple[Path, str]]:
    here = Path(cwd)
    out, seen = [], set()
    for tokens in commands:
        t, _ = strip_prefix_ex(tokens)
        if not t:
            continue
        prog = program_name(_unesc(t[0]))
        if prog in CD_WORDS:
            dest = _positional(t[1:])
            if dest:
                here = here / dest[0]
            continue
        if prog != "git":
            t = runner_payload(tokens, {"git"})
            if not t:
                continue
        folder, rest = _split_globals([_unesc(x) for x in t[1:]], here)
        if not rest:
            continue
        target = _wipes(rest[0], rest[1:], folder)
        if target is None or not target.exists():
            continue  # a folder that does not exist yet holds nothing to lose
        key = str(target.resolve()).lower()
        if key not in seen:
            seen.add(key)
            out.append((target, f"before-git-{rest[0]}"))
    return out


def save(folder: Path, label: str):
    try:
        r = subprocess.run([sys.executable, str(CHECKPOINT), "save", label, "--repo", str(folder)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=SAVE_TIMEOUT)
    except subprocess.TimeoutExpired:
        return f"checkpoint save took over {SAVE_TIMEOUT} s."
    if r.returncode != 0:
        return r.stderr or f"checkpoint save exited {r.returncode}."
    return None
