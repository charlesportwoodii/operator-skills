"""task-start: open a task (spec 7.7).

Usage: python scripts/task_start.py PLAN N [--restart]      (run from anywhere inside the repo)

Refuses if task N does not exist, all its boxes are ticked, or it already has a start
with no `done` line after it (`--restart` allows a new start and logs it as `restart <id>`). Otherwise saves checkpoint
`task N start`, appends `checkpoint | task N | start <id>` to the ledger, sets Status to
`running` if it was `not started`, and prints the id.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from oplib import ledger, plan as planlib  # noqa: E402
from task_done import Refused, checkpoint, context, find_task, guard  # noqa: E402


def run(plan_arg: str, n: str, restart: bool = False) -> str:
    plan_path, pl, repo, ledger_dir = context(plan_arg)
    task = find_task(pl, n)
    if task.boxes and all(ok for _, ok in task.boxes):
        raise Refused(0, f"task {task.n} is already ticked")
    evs = guard(ledger.events, ledger_dir / "ledger.md", ledger_dir)
    mine = [e for e in evs if e.scope == f"task {task.n}"
            and (e.event == "done" or (e.event == "checkpoint" and e.details.startswith(("start ", "restart "))))]
    if mine and mine[-1].event == "checkpoint" and not restart:
        raise Refused(0, f"task {task.n} already started ({mine[-1].details.split()[1]}); "
                         "pass --restart to start again")
    try:
        cid = checkpoint(repo, "save", f"task {task.n} start")
    except RuntimeError as e:
        raise Refused(0, str(e))
    word = "restart" if mine and mine[-1].event == "checkpoint" else "start"
    ledger.append(ledger_dir, "checkpoint", f"task {task.n}", f"{word} {cid}", plan=str(plan_path))
    if pl.header.get("Status", "").strip().lower() == "not started":
        planlib.set_status(plan_path, "running")
    return cid


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    restart = "--restart" in argv
    argv = [a for a in argv if a != "--restart"]
    if len(argv) != 2:
        print("usage: task_start.py PLAN N [--restart]", file=sys.stderr)
        return 2
    try:
        print(run(argv[0], argv[1], restart))
        return 0
    except Refused as e:
        print(f"task-start: {e.why}", file=sys.stderr)
        return 1
    except (RuntimeError, OSError) as e:
        print(f"task-start: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
