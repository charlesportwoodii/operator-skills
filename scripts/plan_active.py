"""Mark which plan a session is running. The plan hooks read this marker.

  plan_active start PLAN --session ID   write active/<session_id>.json
  plan_active end --session ID          remove it, then run `checkpoint prune`
  plan_active status --session ID       print the marker, or "no active plan"

Marker: {"plan": <abs plan path>, "ledger_dir": <abs ledger dir>, "repo": <abs repo root>}.
start refuses when this session already has a live marker for a different plan. A marker
is live while its plan file exists and its Status is not superseded. A stale
or broken marker, and a marker for the same plan, is replaced.
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from oplib.paths import git_env, state_root  # noqa: E402
from oplib import marker as marker_lib  # noqa: E402
import task_done  # noqa: E402

CHECKPOINT = Path(__file__).resolve().parent / "checkpoint.py"


def _marker_path(session: str) -> Path:
    if not marker_lib.valid_session(session):
        raise SystemExit(f"plan_active: bad session id {session!r} (use A-Z a-z 0-9 . _ -, 1 to 128 characters)")
    return state_root() / "active" / f"{session}.json"


def _read(path: Path):
    return marker_lib.read_marker(path)


def _same(a, b) -> bool:
    return os.path.normcase(str(Path(a).resolve())) == os.path.normcase(str(Path(b).resolve()))


def cmd_start(a) -> int:
    path = _marker_path(a.session)
    try:
        plan_path, _pl, repo, ledger_dir = task_done.context(a.plan)
    except task_done.Refused as e:
        print(f"plan_active: {e.why}", file=sys.stderr)
        return 1
    old = _read(path)
    if old and marker_lib.is_live(old) and not _same(old["plan"], plan_path):
        print(f"plan_active: session {a.session} already runs {old['plan']}; "
              "run `plan_active end` first", file=sys.stderr)
        return 1
    marker = {"plan": str(plan_path), "ledger_dir": str(Path(ledger_dir).resolve()),
              "repo": str(Path(repo).resolve())}
    marker_lib.write_marker(path, marker)
    print(json.dumps(marker))
    return 0


def cmd_end(a) -> int:
    path = _marker_path(a.session)
    try:
        path.unlink()
    except FileNotFoundError:
        pass
    r = subprocess.run([sys.executable, str(CHECKPOINT), "prune"], capture_output=True, text=True,
                       env=git_env())
    if r.returncode != 0:
        print(f"plan_active: checkpoint prune failed: {(r.stderr or r.stdout).strip()}", file=sys.stderr)
    return 0


def cmd_status(a) -> int:
    marker = _read(_marker_path(a.session))
    print(json.dumps(marker) if marker else "no active plan")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="plan_active")
    sub = p.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("start"); sp.add_argument("plan"); sp.add_argument("--session", required=True)
    sp = sub.add_parser("end"); sp.add_argument("--session", required=True)
    sp = sub.add_parser("status"); sp.add_argument("--session", required=True)
    a = p.parse_args(argv)
    return {"start": cmd_start, "end": cmd_end, "status": cmd_status}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
