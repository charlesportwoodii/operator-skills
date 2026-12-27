"""task-done: the only way to close a task (spec 7.7).

Usage: python scripts/task_done.py PLAN N      (run from anywhere inside the repo)

Six steps, in order. The first failure prints `task-done: step <k> failed: <why>` to
stderr and exits 1. Step 0 is a refusal before the steps start (bad plan or task, a file
that cannot be read, a task already closed).

A refused call leaves plan.md and ledger.md byte-identical. Two things can remain:
- proofs/task-N/test.txt (step 3 output, kept so the failure can be read);
- the `task N done` checkpoint from step 4, when step 5 or 6 fails afterwards. It is a
  harmless snapshot in the private store; it is not logged.
Writes are all-or-nothing: plan writes go through a temp file and os.replace, the original
plan bytes are put back on any error after the tick, `checkpoint mark-done` runs before the
ledger line, and the ledger line is appended last. (If the ledger append fails after
mark-done, the store keeps its done_at mark; prune only deletes it after 14 days.)

The `Ledger:` header value is cut at the first " (" (the real plan writes
`path (in the new repo)`); a ledger path that itself holds " (" is not supported.

  1 review   `review-clean` or `review-parked` for scope `task N`, or for scope
             `phase <heading text>` when the task is not Risk: high (or `plan` when the plan has no `## Phase` headings)
  2 proof    the Proof block names a Test or an Artifact; each artifact resolves inside
             <ledger dir>/proofs/task-N/, exists, and has a non-empty `Observed:` entry; an operator proof needs an `operator-answer` after the last
             `awaiting-operator`; each image artifact is in the image-read log of the
             session whose active marker names this plan
  3 test     a blank `Test:` line fails; otherwise run Proof.test with the repo as cwd; output to proofs/task-N/test.txt
  4 save     checkpoint `task N done`
  5 tick     tick the boxes of task N; Status `done` and `checkpoint mark-done` after the last
  6 ledger   `done | task N | start=<id> done=<id> proofs=<n> review=<clean|parked>`

Success prints `task N closed`.
"""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from oplib import ledger, marker, plan as planlib  # noqa: E402
from oplib.paths import git_env, plan_repo, state_root  # noqa: E402

CHECKPOINT = Path(__file__).resolve().parent / "checkpoint.py"
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}


class Refused(Exception):
    def __init__(self, step: int, why: str):
        super().__init__(why)
        self.step = step
        self.why = why


def guard(fn, label, *args):
    """Call fn(*args); an unreadable or non-UTF-8 file becomes a step 0 refusal."""
    try:
        return fn(*args)
    except (OSError, UnicodeDecodeError) as e:
        raise Refused(0, f"cannot read {label}: {e}")


def context(plan_arg: str):
    """Return (plan_path, plan, repo, ledger_dir)."""
    plan_path = Path(plan_arg).resolve()
    if not plan_path.is_file():
        raise Refused(0, f"no plan file: {plan_arg}")
    repo = plan_repo(plan_path)
    pl = guard(planlib.load, plan_path, plan_path)
    raw = pl.header.get("Ledger", "")
    raw = raw.split(" (")[0].strip()
    if not raw:
        raise Refused(0, "plan has no Ledger: header")
    ledger_dir = (repo / raw).parent
    return plan_path, pl, repo, ledger_dir


def find_task(pl, n: str):
    for t in pl.tasks:
        if t.n == str(n):
            return t
    raise Refused(0, f"no task {n} in the plan")


def checkpoint(repo: Path, *args: str) -> str:
    r = subprocess.run([sys.executable, str(CHECKPOINT), *args, "--repo", str(repo)],
                       capture_output=True, text=True, env=git_env())
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip() or f"checkpoint {args[0]} failed")
    return r.stdout.strip()


def _norm(p) -> str:
    return os.path.normcase(str(Path(p).resolve()))


def _artifact_rel(art: str, n: str) -> str:
    art = art.replace("\\", "/").strip()
    return art if "/" in art else f"proofs/task-{n}/{art}"


def _review(evs, task, n, no_phases=False):
    scopes = {f"task {n}"}
    if not task.risk_high:
        scopes.add("plan" if no_phases else f"phase {task.phase}")
    kinds = [e.event for e in evs if e.event in ("review-clean", "review-parked") and e.scope in scopes]
    if not kinds:
        why = f"no review-clean or review-parked for task {n}"
        if not task.risk_high:
            why += " or plan" if no_phases else f" or {task.phase!r}"
        raise Refused(1, why)
    return "clean" if kinds[-1] == "review-clean" else "parked"


def _active_sessions(plan_path: Path) -> list[str]:
    out = []
    d = state_root() / "active"
    if d.is_dir():
        for f in sorted(d.glob("*.json")):
            try:
                data = marker.read_marker(f)  # retries once on an empty file
                if data and _norm(data["plan"]) == _norm(plan_path):
                    out.append(f.stem)
            except (OSError, ValueError, KeyError, TypeError):
                continue
    return out


def _image_reads(sessions) -> set[str]:
    """Normalised paths of images these sessions opened: one file per image in
    imagereads/<session>/, plus the older imagereads/<session>.log."""
    read = set()
    base = state_root() / "imagereads"
    for s in sessions:
        folder = base / s
        if folder.is_dir():
            for f in folder.glob("*.txt"):
                try:
                    text = f.read_text(encoding="utf-8", errors="replace").strip()
                except OSError:
                    continue
                if text:
                    read.add(_norm(text))
        log = base / f"{s}.log"
        if log.is_file():
            for ln in log.read_text(encoding="utf-8", errors="replace").splitlines():
                if ln.strip():
                    read.add(_norm(ln.strip()))
    return read


def _inside(base: Path, p: Path) -> bool:
    b = _norm(base)
    q = _norm(p)
    return q == b or q.startswith(b + os.sep)


def _proof(task, n, ledger_dir, plan_path, evs) -> int:
    pr = task.proof
    if not pr.artifacts and not pr.has_test_line:
        raise Refused(2, "no proof: the Proof block names no Test and no Artifact")
    base = ledger_dir / "proofs" / f"task-{n}"
    rels = [_artifact_rel(a, n) for a in pr.artifacts]
    for art, rel in zip(pr.artifacts, rels):
        if not _inside(base, ledger_dir / rel):
            raise Refused(2, f"artifact outside proofs/task-{n}: {art}")
    for art, rel in zip(pr.artifacts, rels):
        if not (ledger_dir / rel).is_file():
            raise Refused(2, f"artifact missing: {rel}")
    raw = guard(ledger.observed, ledger_dir / f"*-task-{n}.md", ledger_dir, n)
    repo = plan_repo(plan_path)
    # An Observed path counts for an artifact when both resolve to the same file: the path as
    # written relative to the ledger dir, relative to the repo root, or absolute. A bare file
    # name means that name inside this task's proofs folder.
    obs = {}
    for k, v in raw.items():
        k = k.replace("\\", "/").strip()
        cands = [Path(k)] if Path(k).is_absolute() else [ledger_dir / k, repo / k]
        if "/" not in k:
            cands.append(base / k)
        for c in cands:
            obs.setdefault(_norm(c), v)
    for art, rel in zip(pr.artifacts, rels):
        key = _norm(ledger_dir / rel)
        if key not in obs:
            raise Refused(2, f"no Observed: line for {rel}")
        if not obs[key].strip():
            raise Refused(2, f"Observed line for {rel} is empty")
    if pr.operator:
        scope = f"task {n}"
        mine = [e for e in evs if e.scope == scope and e.event in ("awaiting-operator", "operator-answer")]
        last_wait = max((i for i, e in enumerate(mine) if e.event == "awaiting-operator"), default=-1)
        if not any(e.event == "operator-answer" for e in mine[last_wait + 1:]):
            raise Refused(2, "awaiting operator")
    images = [rel for rel in rels if Path(rel).suffix.lower() in IMAGE_EXT]
    if images:
        sessions = _active_sessions(plan_path)
        if not sessions:
            raise Refused(2, "no active plan session; run plan_active start")
        read = _image_reads(sessions)
        for rel in images:
            if _norm(ledger_dir / rel) not in read:
                raise Refused(2, f"image not opened in this session: {rel}")
    return len(rels)


def _test(task, n, ledger_dir, repo):
    cmd = task.proof.test
    if not cmd:
        if task.proof.has_test_line:
            raise Refused(3, "Test line is empty")
        return
    out = ledger_dir / "proofs" / f"task-{n}" / "test.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    # A Test line may name several commands in backticks ("`a`, then `b`"). Each runs in
    # order, and the first failure stops the run.
    parts = re.findall(r"`([^`]+)`", cmd) or [cmd]
    # "(in <folder>)" after the commands runs them in that folder, for a task whose work
    # lives outside the repo.
    where = re.search(r"\(in `?([^)`]+)`?\)", cmd)
    if where and Path(where.group(1).strip()).is_dir():
        repo = Path(where.group(1).strip())
    bash = _posix_shell()
    output = b""
    for part in parts:
        if bash:
            r = subprocess.run([bash, "-c", part], cwd=repo, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        else:
            r = subprocess.run(part, shell=True, cwd=repo, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        output += f"$ {part}\n".encode() + r.stdout
        if r.returncode != 0:
            out.write_bytes(output)
            raise Refused(3, f"test exited {r.returncode}: {part} (output in {out})")
    out.write_bytes(output)


def _posix_shell():
    """Git Bash on Windows, so `VAR=x cmd` lines run as written. None elsewhere, where the
    default shell already reads them. WSL's System32 bash is never used."""
    if os.name != "nt":
        return None
    for cand in (r"C:\Program Files\Git\bin\bash.exe", shutil.which("bash")):
        if cand and Path(cand).is_file() and "system32" not in cand.lower():
            return cand
    return None


def _start_id(evs, n) -> str:
    """The first `start <id>` after the task's last done line. Restarts never move it."""
    scope = f"task {n}"
    last_done = max((i for i, e in enumerate(evs) if e.event == "done" and e.scope == scope), default=-1)
    for e in evs[last_done + 1:]:
        if e.event == "checkpoint" and e.scope == scope and e.details.startswith("start "):
            return e.details.split()[1]
    return "none"


def run(plan_arg: str, n: str) -> str:
    plan_path, pl, repo, ledger_dir = context(plan_arg)
    task = find_task(pl, n)
    n = task.n
    evs = guard(ledger.events, ledger_dir / "ledger.md", ledger_dir)
    if task.boxes and all(ok for _, ok in task.boxes) and any(
            e.event == "done" and e.scope == f"task {n}" for e in evs):
        raise Refused(0, f"task {n} already closed")
    review = _review(evs, task, n, not any(pl.phases))
    proofs = _proof(task, n, ledger_dir, plan_path, evs)
    _test(task, n, ledger_dir, repo)
    try:
        done_id = checkpoint(repo, "save", f"task {n} done")
    except RuntimeError as e:
        raise Refused(4, str(e))
    orig = plan_path.read_bytes()
    step = 5
    try:
        planlib.tick_task(plan_path, n)
        after = planlib.load(plan_path)
        if all(ok for t in after.tasks for _, ok in t.boxes):
            planlib.set_status(plan_path, "done")
            checkpoint(repo, "mark-done")
        step = 6
        ledger.append(ledger_dir, "done", f"task {n}",
                      f"start={_start_id(evs, n)} done={done_id} proofs={proofs} review={review}",
                      plan=str(plan_path))
    except Exception as e:  # put the plan back; the ledger line is last, so it is not written
        try:
            if plan_path.read_bytes() != orig:
                planlib.write_atomic(plan_path, orig)
        except OSError:
            pass
        raise Refused(step, f"{type(e).__name__}: {e}")
    return f"task {n} closed"


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2:
        print("usage: task_done.py PLAN N", file=sys.stderr)
        return 2
    try:
        print(run(argv[0], argv[1]))
        return 0
    except Refused as e:
        print(f"task-done: step {e.step} failed: {e.why}", file=sys.stderr)
        return 1
    except (RuntimeError, OSError, KeyError) as e:
        print(f"task-done: step 0 failed: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
