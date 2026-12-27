"""Private checkpoints of a repo, kept in a git store outside the repo (spec 7.3).

The store is %LOCALAPPDATA%/sidekick/checkpoints/<repo>-<hash>.git. Git runs with
--git-dir set to the store and --work-tree set to the repo, so the repo's own
.git is only read, never written. The store borrows the repo's objects through
objects/info/alternates, so content the repo already has costs nothing.

Usage:
  checkpoint save LABEL [--skip-file F]   prints the checkpoint id
    --skip-file F replaces the stored list of skipped paths. Without it, save keeps the
    last list.
  checkpoint diff FROM [TO] [--brief-files A,B] --out FILE
  checkpoint list
  checkpoint show ID                      one line per file: ok|missing <path>
  checkpoint restore ID [PATH ...]        operator only (SIDEKICK_RESTORE=1)
  checkpoint mark-done                    starts the 14-day keep time
  checkpoint prune                        deletes stores done over 14 days ago
All commands take --repo P (default: the current folder). prune ignores it: it works on
all stores.
"""
import argparse
import json
import os
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from oplib.paths import common_dir, git_env, repo_root, state_root, store_for  # noqa: E402

SIZE_LIMIT = 5 * 1024 * 1024
KEEP_DAYS = 14
IDENTITY = {
    "GIT_AUTHOR_NAME": "sidekick-checkpoint",
    "GIT_AUTHOR_EMAIL": "checkpoint@localhost",
    "GIT_COMMITTER_NAME": "sidekick-checkpoint",
    "GIT_COMMITTER_EMAIL": "checkpoint@localhost",
}


def fail(msg: str, code: int = 1):
    print(f"checkpoint: {msg}", file=sys.stderr)
    sys.exit(code)


class Store:
    def __init__(self, repo_arg: str | None):
        self.repo = repo_root(Path(repo_arg or os.getcwd()))
        self.path = store_for(self.repo)
        self.meta_path = self.path / "meta.json"

    # -- git plumbing -------------------------------------------------------
    def git(self, *args: str, check: bool = True, input: str | None = None,
            literal: bool = False) -> subprocess.CompletedProcess:
        cmd = ["git", f"--git-dir={self.path}", f"--work-tree={self.repo}"]
        if literal:
            cmd.append("--literal-pathspecs")
        cmd += ["-c", "core.safecrlf=false", "-c", "commit.gpgsign=false",
                "-c", "gc.auto=0", "-c", "core.quotepath=false",
                "-c", f"core.hooksPath={self.hooks_dir()}", *args]
        env = git_env(IDENTITY)
        r = subprocess.run(cmd, cwd=self.repo, capture_output=True, input=input,
                           text=True, encoding="utf-8", errors="replace", env=env)
        if check and r.returncode != 0:
            fail(f"git {' '.join(args[:2])} failed: {r.stderr.strip()}")
        return r

    def hooks_dir(self) -> Path:
        """An empty folder in the store (made by ensure): no global hook runs for store commits."""
        return self.path / "no-hooks"

    def has_commits(self) -> bool:
        return self.git("rev-parse", "-q", "--verify", "HEAD", check=False).returncode == 0

    def resolve(self, ref: str) -> str:
        r = self.git("rev-parse", "-q", "--verify", f"{ref}^{{commit}}", check=False)
        if r.returncode != 0:
            fail(f"no checkpoint {ref!r}")
        return r.stdout.strip()

    # -- metadata -----------------------------------------------------------
    def meta(self) -> dict:
        if self.meta_path.exists():
            return json.loads(self.meta_path.read_text(encoding="utf-8"))
        return {}

    def write_meta(self, **changes):
        data = self.meta()
        data.update(changes)
        self.meta_path.write_text(json.dumps(data, indent=2), encoding="utf-8", newline="\n")

    def clear_meta(self, key: str):
        data = self.meta()
        if data.pop(key, None) is not None:
            self.meta_path.write_text(json.dumps(data, indent=2), encoding="utf-8", newline="\n")

    # -- setup --------------------------------------------------------------
    def ensure(self):
        if not (self.path / "HEAD").exists():
            self.path.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(["git", "init", "-q", "--bare", str(self.path)], check=True,
                           env=git_env())
            self.write_meta(repo=str(self.repo), created=time.time())
        # Borrow the repo's objects (read-only). Rewritten every time, so a
        # moved main repo or a new worktree link is picked up.
        objects = (common_dir(self.repo) / "objects").as_posix()
        self.hooks_dir().mkdir(exist_ok=True)
        info = self.path / "objects" / "info"
        info.mkdir(parents=True, exist_ok=True)
        (info / "alternates").write_text(objects + "\n", encoding="utf-8", newline="\n")
        # Line-ending settings that live in the repo's own config must match,
        # or no blob would match the repo's and nothing could be borrowed.
        for key in ("core.autocrlf", "core.eol"):
            r = subprocess.run(["git", "-C", str(self.repo), "config", "--local", "--get", key],
                               capture_output=True, text=True, env=git_env())
            if r.returncode == 0:
                subprocess.run(["git", f"--git-dir={self.path}", "config", key,
                                r.stdout.strip()], check=True, env=git_env())
            else:
                subprocess.run(["git", f"--git-dir={self.path}", "config", "--unset-all", key],
                               env=git_env())  # exit 5 when it was not set: fine

    # -- what to leave out ----------------------------------------------------
    def write_exclude(self, extra: list[str]):
        parts = []
        repo_exclude = common_dir(self.repo) / "info" / "exclude"
        if repo_exclude.exists():
            parts.append(repo_exclude.read_text(encoding="utf-8", errors="replace"))
        skip = self.path / "skip.txt"
        if skip.exists():
            parts.append("# checkpoint-skip\n" + skip.read_text(encoding="utf-8"))
        if extra:
            parts.append("# over the size limit\n" + "\n".join(extra))
        target = self.path / "info" / "exclude"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("\n".join(parts) + "\n", encoding="utf-8", newline="\n")

    @staticmethod
    def _pattern(path: str) -> str:
        out = "".join("\\" + c if c in "*?[]\\" else c for c in path)
        if out[:1] in ("#", "!"):
            out = "\\" + out
        return "/" + out

    def fence(self, skip_file: str | None):
        if skip_file:
            shutil.copyfile(skip_file, self.path / "skip.txt")
        self.write_exclude([])
        listed = self.git("ls-files", "-z", "-c", "-o", "--exclude-standard").stdout
        large = []
        for rel in filter(None, listed.split("\0")):
            try:
                if (self.repo / rel).stat().st_size > SIZE_LIMIT:
                    large.append(rel)
            except OSError:
                pass
        self.write_exclude([self._pattern(p) for p in large])
        # Files saved before but now ignored, skipped or too large leave the index.
        now_ignored = self.git("ls-files", "-z", "-c", "-i", "--exclude-standard").stdout
        if now_ignored.strip("\0"):
            self.git("rm", "-q", "--cached", "--ignore-unmatch",
                     "--pathspec-from-file=-", "--pathspec-file-nul",
                     input=now_ignored, literal=True)

    # -- borrowed objects that are gone ---------------------------------------
    def missing(self, entries: list[tuple[str, str]]) -> list[tuple[str, str]]:
        if not entries:
            return []
        out = self.git("cat-file", "--batch-check",
                       input="".join(sha + "\n" for sha, _ in entries)).stdout.splitlines()
        return [e for e, line in zip(entries, out) if line.endswith(" missing")]

    def tree_entries(self, ref: str) -> list[tuple[str, str]]:
        raw = self.git("ls-tree", "-r", "-z", "--full-tree", ref).stdout
        entries = []
        for rec in filter(None, raw.split("\0")):
            meta, path = rec.split("\t", 1)
            _mode, kind, sha = meta.split()
            if kind == "blob":
                entries.append((sha, path))
        return entries

    def index_entries(self) -> list[tuple[str, str]]:
        raw = self.git("ls-files", "-s", "-z").stdout
        entries = []
        for rec in filter(None, raw.split("\0")):
            meta, path = rec.split("\t", 1)
            entries.append((meta.split()[1], path))
        return entries

    def repair(self):
        """Copy back borrowed objects the repo lost, when the work tree still has them."""
        wanted = set(self.index_entries())
        if self.has_commits():
            wanted |= set(self.tree_entries("HEAD"))
        gone = self.missing(sorted(wanted))
        if not gone:
            return
        fixed = 0
        for sha, path in gone:
            f = self.repo / path
            if not f.is_file():
                continue
            h = self.git("hash-object", f"--path={path}", "--", str(f)).stdout.strip()
            if h == sha:
                self.git("hash-object", "-w", f"--path={path}", "--", str(f))
                fixed += 1
        left = len(gone) - fixed
        print(f"checkpoint: repaired {fixed} borrowed objects the repo no longer has"
              + (f"; {left} cannot be recovered, so older checkpoints cannot restore"
                 " those paths (see `show`)" if left else ""), file=sys.stderr)
        if self.missing(self.index_entries()):
            # The index points at content that is gone: rebuild it from the work tree.
            self.git("read-tree", "--empty")


# -- commands ------------------------------------------------------------------
def cmd_save(s: Store, a):
    s.ensure()
    s.fence(a.skip_file)
    s.repair()
    s.git("add", "-A")
    s.git("commit", "-q", "--allow-empty", "--no-verify", "-m", a.label)
    cid = s.git("rev-parse", "--short=12", "HEAD").stdout.strip()
    head = subprocess.run(["git", "-C", str(s.repo), "rev-parse", "-q", "--verify", "HEAD"],
                          capture_output=True, text=True, env=git_env()).stdout.strip() or None
    s.write_meta(last_save=time.time(), last_repo_head=head)
    s.clear_meta("done_at")  # a store in use again is not done
    print(cid)


def cmd_diff(s: Store, a):
    frm = s.resolve(a.frm)
    to = s.resolve(a.to or "HEAD")
    stat_text = s.git("diff", "--stat=120", frm, to).stdout
    names = [n for n in s.git("diff", "--name-only", "-z", frm, to).stdout.split("\0") if n]
    body = s.git("diff", "-U5", frm, to).stdout
    lines = [f"# Checkpoint diff {a.frm}..{a.to or 'HEAD'}", "",
             f"Repo: {s.repo}", "", "## Stat", "", "```", stat_text.rstrip(), "```", ""]
    if a.brief_files is not None:
        brief = [b.strip().replace("\\", "/").rstrip("/")
                 for b in a.brief_files.split(",") if b.strip()]
        outside = [n for n in names
                   if not any(n == b or n.startswith(b + "/") for b in brief)]
        lines += ["## Changed outside this task", "",
                  "Not named in the task brief. Another session or the operator may have"
                  " changed these; do not count them as the task's work.", ""]
        lines += [f"- {n}" for n in outside] or ["- (none)"]
        lines.append("")
    lines += ["## Diff", "", "```diff", body.rstrip(), "```", ""]
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    print(str(out))


def cmd_list(s: Store, a):
    if (s.path / "HEAD").exists() and s.has_commits():
        print(s.git("log", "--abbrev=12", "--format=%h  %ci  %s").stdout.rstrip())


def cmd_show(s: Store, a):
    ref = s.resolve(a.id)
    entries = s.tree_entries(ref)
    gone = set(s.missing(entries))
    for e in entries:
        print(f"{'missing' if e in gone else 'ok'} {e[1]}")


def cmd_restore(s: Store, a):
    if os.environ.get("SIDEKICK_RESTORE") != "1":
        fail("only the operator runs restore, with /checkpoint-restore.", 3)
    ref = s.resolve(a.id)
    save_args = argparse.Namespace(label="before-restore", skip_file=None)
    cmd_save(s, save_args)
    s.git("checkout", ref, "--", *(a.paths or ["."]), literal=bool(a.paths))
    print(f"restored {', '.join(a.paths) if a.paths else 'all files'} from {a.id}")


def cmd_mark_done(s: Store, a):
    if not (s.path / "HEAD").exists():
        fail("no store for this repo")
    s.write_meta(done_at=time.time())


def _force_remove(func, path, _exc):
    os.chmod(path, stat.S_IWRITE)
    func(path)


def cmd_prune(_s, a):
    root = state_root() / "checkpoints"
    if not root.exists():
        return
    now = time.time()
    for store in root.glob("*.git"):
        meta = store / "meta.json"
        try:
            done_at = json.loads(meta.read_text(encoding="utf-8")).get("done_at")
        except (OSError, ValueError):
            continue
        if done_at and now - done_at > KEEP_DAYS * 86400:
            shutil.rmtree(store, onerror=_force_remove)
            print(f"pruned {store.name}")


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(prog="checkpoint")
    p.add_argument("--repo")
    sub = p.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("save"); sp.add_argument("label"); sp.add_argument("--skip-file")
    sp.add_argument("--repo", dest="repo_sub")
    sp = sub.add_parser("diff"); sp.add_argument("frm"); sp.add_argument("to", nargs="?")
    sp.add_argument("--brief-files"); sp.add_argument("--out", required=True)
    sp.add_argument("--repo", dest="repo_sub")
    sp = sub.add_parser("list"); sp.add_argument("--repo", dest="repo_sub")
    sp = sub.add_parser("show"); sp.add_argument("id"); sp.add_argument("--repo", dest="repo_sub")
    sp = sub.add_parser("restore"); sp.add_argument("id"); sp.add_argument("paths", nargs="*")
    sp.add_argument("--repo", dest="repo_sub")
    sp = sub.add_parser("mark-done"); sp.add_argument("--repo", dest="repo_sub")
    sp = sub.add_parser("prune"); sp.add_argument("--repo", dest="repo_sub")
    a = p.parse_args(argv)
    handlers = {"save": cmd_save, "diff": cmd_diff, "list": cmd_list, "show": cmd_show,
                "restore": cmd_restore, "mark-done": cmd_mark_done, "prune": cmd_prune}
    if a.cmd == "prune":
        cmd_prune(None, a)
        return
    s = Store(getattr(a, "repo_sub", None) or a.repo)
    handlers[a.cmd](s, a)


if __name__ == "__main__":
    main()
