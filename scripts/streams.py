"""streams: git worktrees beside the repo, made and ended only by the operator (spec 7.8).

Usage (run from the repo, or a stream of it; --repo P overrides):
  streams new NAME --branch B [--plan P] [--spec S]
  streams list
  streams end NAME [--force]   (mirrors docs/superpowers/plans, specs and docs/findings back)

A stream lives in <repo-parent>/<repo>.streams/NAME. This script never commits and never
deletes a branch. The operator runs it with /stream-new, /stream-list, /stream-end.
"""
import argparse
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from oplib.paths import common_dir, git_env, repo_root, state_root, store_for  # noqa: E402

PLANS = Path("docs/superpowers/plans")
SPECS = Path("docs/superpowers/specs")
FINDINGS = Path("docs/findings")
MIRRORED = (PLANS, SPECS, FINDINGS)
# Ignored entries with these names are build output: end may delete them.
BUILD_ANYWHERE = {"target", "node_modules", "__pycache__", ".pytest_cache", ".venv"}  # any depth
BUILD_TOP_ONLY = {"build", "dist", "out", ".gradle"}  # only at the top of the stream
CARGO_CONFIG = '[profile.dev]\ndebug = "line-tables-only"\n'
SCCACHE_LINES = '\n[build]\nrustc-wrapper = "sccache"\n'


def fail(msg: str, code: int = 1):
    print(f"streams: {msg}", file=sys.stderr)
    sys.exit(code)


def git(cwd: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=git_env())
    if check and r.returncode != 0:
        fail(f"git {' '.join(args[:3])} failed: {r.stderr.strip()}")
    return r


def main_repo(start: str | None) -> Path:
    """The main work tree, even when started from inside a stream."""
    here = repo_root(Path(start or os.getcwd()))
    return common_dir(here).parent


def streams_root(repo: Path) -> Path:
    return repo.parent / f"{repo.name}.streams"


def check_name(name: str):
    if not name or name in (".", "..") or any(c in name for c in '/\\:*?"<>|') or name.startswith("."):
        fail(f"bad stream name {name!r}")


def force_remove(func, path, _exc):
    os.chmod(path, stat.S_IWRITE)
    func(path)


def rmtree(path: Path):
    shutil.rmtree(path, onerror=force_remove)


def branch_of(folder: Path) -> str:
    r = git(folder, "rev-parse", "--abbrev-ref", "HEAD", check=False)
    out = r.stdout.strip()
    return out if r.returncode == 0 and out != "HEAD" else "(detached)"


def is_link(p: str) -> bool:
    return os.path.islink(p) or os.path.isjunction(p)


def folder_mb(folder: Path) -> float:
    total = 0
    for root, dirs, files in os.walk(folder, followlinks=False):
        dirs[:] = [d for d in dirs if not is_link(os.path.join(root, d))]
        for f in files:
            p = os.path.join(root, f)
            if is_link(p):
                continue
            try:
                total += os.lstat(p).st_size
            except OSError:
                pass
    return total / (1024 * 1024)


def copy_into(src: str, dest_dir: Path):
    p = Path(src)
    if not p.is_file():
        fail(f"no such file: {src}")
    dest_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(p, dest_dir / p.name)
    print(f"copied {p.name} to {dest_dir}")


def cmd_new(a):
    repo = main_repo(a.repo)
    check_name(a.name)
    for label, f in (("plan", a.plan), ("spec", a.spec)):
        if f and not Path(f).is_file():
            fail(f"no such {label} file: {f}")
    folder = streams_root(repo) / a.name
    if folder.exists():
        fail(f"stream folder exists: {folder}")
    if git(repo, "show-ref", "--verify", "--quiet", f"refs/heads/{a.branch}",
           check=False).returncode == 0:
        fail(f"branch exists: {a.branch}")
    folder.parent.mkdir(parents=True, exist_ok=True)
    git(repo, "worktree", "add", "-b", a.branch, str(folder))
    write_record(repo, folder)
    print(f"stream {a.name} on branch {a.branch}: {folder}")
    if a.plan:
        copy_into(a.plan, folder / PLANS)
    if a.spec:
        copy_into(a.spec, folder / SPECS)
    if (repo / "Cargo.toml").is_file():
        cfg = streams_root(repo) / ".cargo" / "config.toml"
        if cfg.exists():
            print(f"cargo config exists, kept as is: {cfg}")
        else:
            cfg.parent.mkdir(parents=True, exist_ok=True)
            text = CARGO_CONFIG + (SCCACHE_LINES if shutil.which("sccache") else "")
            cfg.write_text(text, encoding="utf-8", newline="\n")
            print(f"wrote cargo config: {cfg}" + (" (with sccache)" if "sccache" in text else ""))


def cmd_list(a):
    repo = main_repo(a.repo)
    root = streams_root(repo)
    if not root.is_dir():
        print("no streams")
        return
    rows = []
    for d in sorted(root.iterdir()):
        if d.is_dir() and not d.name.startswith(".") and not is_link(str(d)):
            rows.append((d.name, branch_of(d), folder_mb(d)))
    if not rows:
        print("no streams")
    for name, branch, mb in rows:
        print(f"{name}  {branch}  {mb:.1f} MB")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def nsha(path: Path) -> str:
    """Hash with CRLF read as LF: a checkout with autocrlf rewrites line endings."""
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def record_path(folder: Path) -> Path:
    """Where `new` keeps the hashes of main's plan/spec/findings files (one file per stream)."""
    return state_root() / "streams" / (store_for(folder).stem + ".json")


def mirrored_files(root: Path):
    for sub in MIRRORED:
        base = root / sub
        if base.is_dir():
            for p in sorted(base.rglob("*")):
                if p.is_file() and not is_link(str(p)):
                    yield sub / p.relative_to(base), p


def write_record(repo: Path, folder: Path):
    """sha256 of every plan/spec/findings file in main when the stream was made."""
    hashes = {rel.as_posix(): sha(p) for rel, p in mirrored_files(repo)}
    rec = record_path(folder)
    rec.parent.mkdir(parents=True, exist_ok=True)
    norm = {rel.as_posix(): nsha(p) for rel, p in mirrored_files(repo)}
    rec.write_text(json.dumps({"main_hashes": hashes, "main_hashes_lf": norm}, indent=1), encoding="utf-8", newline="\n")


def load_record(folder: Path) -> tuple[dict, dict]:
    try:
        data = json.loads(record_path(folder).read_text(encoding="utf-8"))
        return data.get("main_hashes", {}), data.get("main_hashes_lf", {})
    except (OSError, ValueError):
        return {}, {}


def dirty_lines(folder: Path) -> list[str]:
    """Porcelain lines of the stream, minus mirrored files: end mirrors those back."""
    out = git(folder, "status", "--porcelain", "--untracked-files=all").stdout
    prefixes = tuple(m.as_posix() + "/" for m in MIRRORED)
    keep = []
    for line in out.splitlines():
        path = line[3:].strip().strip('"').replace("\\", "/")
        if " -> " in path:
            path = path.split(" -> ", 1)[1]
        if path.startswith(prefixes):
            continue
        keep.append(line)
    return keep


def is_build_output(path: str) -> bool:
    parts = path.rstrip("/").split("/")
    return bool(BUILD_ANYWHERE.intersection(parts)) or parts[0] in BUILD_TOP_ONLY


def ignored_entries(folder: Path) -> tuple[list[str], list[str]]:
    """(entries that are not known build output, build-output entries) among ignored paths."""
    out = git(folder, "status", "--porcelain", "--ignored", "--untracked-files=all").stdout
    odd, known = [], []
    prefixes = tuple(m.as_posix() + "/" for m in MIRRORED)
    for line in out.splitlines():
        if not line.startswith("!! "):
            continue
        path = line[3:].strip().strip('"').replace("\\", "/")
        if path.startswith(prefixes):
            continue  # mirrored back, not deleted
        (known if is_build_output(path) else odd).append(path)
    return odd, known


def mirror_back(folder: Path, repo: Path):
    recorded, recorded_lf = load_record(folder)
    copied, conflicts = [], []
    for rel, src in mirrored_files(folder):
        key = rel.as_posix()
        dest = repo / rel
        src_hash = sha(src)
        if dest.exists():
            dest_hash = sha(dest)
            if dest_hash == src_hash:
                continue
            if recorded_lf.get(key) == nsha(src):
                continue  # the stream did not edit it; main has newer work
            # findings are never replaced; plans and specs only when main is unchanged since new
            findings = rel.parts[:2] == FINDINGS.parts
            if findings or recorded.get(key) != dest_hash:
                alt = dest.with_name(dest.stem + ".from-stream" + dest.suffix)
                shutil.copyfile(src, alt)
                why = ("exists in the main repo and differs" if findings
                       else "changed in the main repo since the stream began")
                conflicts.append((key, alt.relative_to(repo).as_posix(), why))
                continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
        copied.append(key)
    print(f"mirrored {len(copied)} plan/spec/findings file(s) to the main repo"
          + "".join(f"\n  {c}" for c in copied))
    for key, alt, why in conflicts:
        print(f"WARNING: {key} {why}; the stream's copy is at {alt}")


def worktree_blocks(repo: Path) -> list[dict]:
    blocks, cur = [], None
    for line in git(repo, "worktree", "list", "--porcelain").stdout.splitlines():
        if line.startswith("worktree "):
            cur = {"path": os.path.normcase(os.path.realpath(line[9:])), "locked": False}
            blocks.append(cur)
        elif cur is not None and line.split(" ", 1)[0] == "locked":
            cur["locked"] = True
    return blocks


def cmd_end(a):
    repo = main_repo(a.repo)
    check_name(a.name)
    folder = streams_root(repo) / a.name
    if not folder.is_dir():
        fail(f"no such stream: {a.name}")
    mine = os.path.normcase(os.path.realpath(folder))
    block = next((b for b in worktree_blocks(repo) if b["path"] == mine), None)
    if block is None:
        fail(f"{folder} is not a worktree of this repo")
    if block["locked"]:
        fail(f"{folder} is a locked worktree; unlock it first. Nothing was removed.")
    here = os.path.normcase(os.path.realpath(os.getcwd()))
    if here == mine or here.startswith(mine + os.sep):
        fail(f"the current folder is inside the stream {a.name}; run end from outside it. "
             "Nothing was removed.")
    dirty = dirty_lines(folder)
    if dirty:
        fail("stream has uncommitted changes; nothing was removed:\n" + "\n".join(dirty))
    odd, known = ignored_entries(folder)
    if odd and not a.force:
        fail("stream has ignored files that are not known build output; nothing was removed:\n"
             + "\n".join(odd) + "\nMove them, or run again with --force.")
    head = git(folder, "rev-parse", "HEAD").stdout.strip()
    unmerged = int(git(repo, "rev-list", "--count", f"HEAD..{head}").stdout.strip() or 0)
    if unmerged and not a.force:
        fail(f"{unmerged} unmerged commit(s) on {branch_of(folder)}; nothing was removed. "
             "Merge them, or run again with --force.")
    store = store_for(folder)
    mirror_back(folder, repo)
    rec = record_path(folder)
    git(repo, "worktree", "remove", "--force", str(folder), check=False)
    if folder.exists():
        rmtree(folder)
    if store.exists():
        rmtree(store)
    if rec.exists():
        rec.unlink()
    git(repo, "worktree", "prune")
    note = f" ({unmerged} unmerged commit(s) dropped from the stream; branch kept)" if unmerged else ""
    print(f"stream {a.name} ended; branch kept{note}")
    for k in known:
        print(f"removed build output: {k}")
    if odd:
        print("deleted ignored files (--force):\n" + "\n".join(odd))


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(prog="streams")
    p.add_argument("--repo")
    sub = p.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("new")
    sp.add_argument("name")
    sp.add_argument("--branch", required=True)
    sp.add_argument("--plan")
    sp.add_argument("--spec")
    sp.add_argument("--repo", default=argparse.SUPPRESS)
    sub.add_parser("list").add_argument("--repo", default=argparse.SUPPRESS)
    sp = sub.add_parser("end")
    sp.add_argument("name")
    sp.add_argument("--force", action="store_true")
    sp.add_argument("--repo", default=argparse.SUPPRESS)
    a = p.parse_args(argv)
    {"new": cmd_new, "list": cmd_list, "end": cmd_end}[a.cmd](a)


if __name__ == "__main__":
    main()
