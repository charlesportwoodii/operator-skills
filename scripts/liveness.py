"""liveness: say which dispatched agents are alive, dead or finished (spec 7.5).

Usage: python scripts/liveness.py PLAN

Reads <ledger dir>/ledger.md (the dir comes from the plan's `Ledger:` header). A
`dispatch` line opens an agent. Its agent id is the first 17-hex-char token in the
details; its role is the word before the id when that is implementer, reviewer,
researcher or recovery (else `agent`); `time box <M> min` is the dispatch time box.
A later dispatch for the same id replaces the earlier one (a resumed agent is alive
again). A dispatch is closed by a later `done` for the same scope, or a later
`replace` whose details start with the agent id (only the first id counts); closed dispatches are not printed.

One output line per open dispatch:
  <agent_id> <role> <scope> alive|dead|finished <minutes since last change>

Agent ledger files: any *.md in the ledger dir (not ledger.md) whose name holds the
role and `<kind>-<id>` for the scope, where kind is `task` or `phase` and id is the
task number or the phase number (`implementer-task-3.md`, `reviewer-phase-1.md`;
a `plan` scope matches a file whose name holds the role and `-plan` (`final-reviewer-plan.md`). `task-3` does not match `task-3b` or `task-33`). The `agent` role matches no file.

Transcripts: `<root>/*/*/subagents/*<agent_id>*.jsonl` and
`<root>/*/*/tasks/<agent_id>.output`. Roots are ~/.claude/projects (subagents) and
<temp>/claude (tasks), or the folders (globs allowed) in SIDEKICK_TRANSCRIPT_ROOTS
(os.pathsep-separated), used for both patterns.

Last change = newest mtime of any matched file, or the dispatch time if that is
later. Time box = max(15, dispatch time box). The last `expect <M> min` note in the
agent's ledger file extends the window to max(last change + box, note time + 1.5 * M).
The note time is the time the line starts with (ISO time, or HH:MM read on the file's
day); a note with no time counts from the file's mtime. alive = now is inside the
window, else dead. finished = a matched ledger file ends with `Task Completed` (bold
and a trailing period are fine; blank trailing lines ignored) and changed after the
dispatch time. Ledger and agent files are read with errors=replace; agent ids are
17 hex digits, either case.
"""
import glob
import os
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from oplib import ledger  # noqa: E402

ROLES = ("implementer", "reviewer", "researcher", "recovery")
_ID = re.compile(r"(?<![0-9a-fA-F])[0-9a-fA-F]{17}(?![0-9a-fA-F])")
# A note line may start with a full ISO time, a date and clock time, or a clock time.
_NOTE_ISO = re.compile(r"^\s*(\d{4}-\d\d-\d\d)[T ](\d\d:\d\d(?::\d\d)?)(Z|[+-]\d\d:?\d\d)?")
_NOTE_CLOCK =re.compile(r"^\s*(\d\d?):(\d\d)(?::(\d\d))?(?!\d)")
_BOX = re.compile(r"time box\s+(\d+(?:\.\d+)?)\s*min", re.I)
_EXPECT = re.compile(r"\bexpect\s+(\d+(?:\.\d+)?)\s*min", re.I)
_SCOPE = re.compile(r"^(task|phase)\s+(?:\S*?\s+)??(\d+[A-Za-z0-9]*)", re.I)
DEFAULT_BOX = 15.0


def _ts(text: str) -> float:
    d = datetime.fromisoformat(text)
    if d.tzinfo is None:
        d = d.astimezone()
    return d.timestamp()


def parse_dispatch(ev):
    """(agent_id, role, box minutes or None) from a dispatch event, or None."""
    m = _ID.search(ev.details)
    if not m:
        return None
    before = ev.details[:m.start()].split()
    role = before[-1].lower() if before and before[-1].lower() in ROLES else "agent"
    b = _BOX.search(ev.details)
    return m.group(0), role, float(b.group(1)) if b else None


def open_dispatches(evs):
    """Open dispatches in ledger order: dict agent_id -> info."""
    opened: dict = {}
    for ev in evs:
        try:
            when = _ts(ev.time)
        except ValueError:
            continue
        if ev.event == "dispatch":
            p = parse_dispatch(ev)
            if p:
                opened.pop(p[0], None)  # a replaced entry moves to the end
                opened[p[0]] = {"id": p[0], "role": p[1], "box": p[2],
                                "scope": ev.scope, "time": when}
        elif ev.event == "done":
            for k in [k for k, v in opened.items() if v["scope"] == ev.scope]:
                del opened[k]
        elif ev.event == "replace":
            m = _ID.search(ev.details)  # only the first id: the dead agent
            if m:
                for k in [k for k in opened if k.lower() == m.group(0).lower()]:
                    del opened[k]
    return opened


def agent_files(ledger_dir: Path, role: str, scope: str) -> list[Path]:
    m = _SCOPE.match(scope)
    if role == "agent":
        return []
    if scope.strip().lower() == "plan":
        needle = re.compile(r"-plan(?![0-9a-z])")  # e.g. final-reviewer-plan.md
    elif m:
        needle = re.compile(rf"{re.escape(m.group(1).lower())}-{re.escape(m.group(2).lower())}(?![0-9a-z])")
    else:
        return []
    out = []
    for f in sorted(Path(ledger_dir).glob("*.md")):
        name = f.stem.lower()
        if f.name == "ledger.md" or role not in name:
            continue
        if needle.search(name):
            out.append(f)
    return out


def transcript_files(agent_id: str) -> list[Path]:
    env = os.environ.get("SIDEKICK_TRANSCRIPT_ROOTS")
    if env:
        sub = tasks = [r for r in env.split(os.pathsep) if r]
    else:
        sub = [str(Path.home() / ".claude" / "projects")]
        tasks = [str(Path(tempfile.gettempdir()) / "claude")]
    found = []
    for root in sub:
        found += glob.glob(os.path.join(root, "*", "*", "subagents", f"*{glob.escape(agent_id)}*.jsonl"))
    for root in tasks:
        found += glob.glob(os.path.join(root, "*", "*", "tasks", f"{glob.escape(agent_id)}.output"))
    return [Path(f) for f in found]


def _text(f: Path) -> str:
    try:
        return f.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _mtime(f: Path):
    try:
        return f.stat().st_mtime
    except OSError:
        return None


def _ends_completed(text: str) -> bool:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    # bold, a trailing period and a leading time still count: **Task Completed**,
    # Task Completed., 2026-12-04T16:05:06 Task Completed, 16:05 | Task Completed
    if not lines:
        return False
    last = ledger.LEAD_TIME.sub("", lines[-1].strip("*_ "), count=1)
    return last.strip("*_ ").rstrip(".").strip("*_ ") == "Task Completed"


def _note_time(line: str, mtime: float):
    """When an agent wrote a note line: its own leading time, else the file's mtime."""
    m = _NOTE_ISO.match(line)
    try:
        if m:
            clock = m.group(2) + (":00" if m.group(2).count(":") == 1 else "")
            tz = m.group(3)
            if tz == "Z":
                tz = "+00:00"
            elif tz and ":" not in tz:
                tz = tz[:3] + ":" + tz[3:]
            return _ts(f"{m.group(1)}T{clock}{tz or ''}")
        m = _NOTE_CLOCK.match(line)
        if m:
            hh, mm, ss = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)
            day = datetime.fromtimestamp(mtime).replace(hour=hh, minute=mm, second=ss, microsecond=0)
            t = day.timestamp()
            return t - 86400 if t > mtime + 120 else t  # a clock time after mtime is yesterday's
    except ValueError:
        pass
    return mtime


def _expect_deadline(files: list[Path]):
    """End of the window the newest `expect <M> min` note gives: its time + 1.5 * M."""
    for f in sorted(files, key=lambda f: _mtime(f) or 0, reverse=True):
        found = None
        for line in _text(f).splitlines():
            m = _EXPECT.search(line)
            if m:
                found = (line, float(m.group(1)))
        if found:
            return _note_time(found[0], _mtime(f) or 0) + found[1] * 1.5 * 60
    return None


def classify(d: dict, ledger_dir: Path, now: float):
    files = agent_files(ledger_dir, d["role"], d["scope"])
    times = [t for t in (_mtime(f) for f in files + transcript_files(d["id"])) if t is not None]
    last = max([d["time"]] + times)
    box = max(DEFAULT_BOX, d["box"] or 0)
    deadline = last + box * 60
    note_end = _expect_deadline(files)
    if note_end is not None:
        deadline = max(deadline, note_end)
    minutes = max(0, int((now - last) // 60))
    finished = any(_ends_completed(_text(f)) and (_mtime(f) or 0) > d["time"] for f in files)
    if finished:
        state = "finished"
    else:
        state = "alive" if now <= deadline else "dead"
    if finished:
        mt = [_mtime(f) for f in files if _mtime(f)]
        minutes = max(0, int((now - max(mt)) // 60))
    return state, minutes


def report(ledger_dir, now=None) -> list[str]:
    ledger_dir = Path(ledger_dir)
    now_ts = (now or datetime.now(timezone.utc)).timestamp()
    out = []
    for d in open_dispatches(ledger.events(ledger_dir, errors="replace")).values():
        state, minutes = classify(d, ledger_dir, now_ts)
        out.append(f"{d['id']} {d['role']} {d['scope']} {state} {minutes}")
    return out


def main(argv):
    if len(argv) != 2:
        print("usage: liveness.py PLAN", file=sys.stderr)
        return 2
    try:
        from task_done import context, Refused
        try:
            _, _, _, ledger_dir = context(argv[1])
        except Refused as e:
            print(f"liveness: {e.why}", file=sys.stderr)
            return 1
        lines = report(ledger_dir)
    except Exception as e:
        print(f"liveness: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    for ln in lines:
        print(ln)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
