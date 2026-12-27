"""Stop hook entry: the lead must not end a turn with agents out and no wake-up (spec 7.5).

Acts only while a plan is active for this session (marker active/<session_id>.json).
Blocks when background_tasks holds a `subagent` entry, holds no `shell` or `monitor`
entry, and session_crons is present and empty (absent = unknown, no block). Blocks are counted in stopblocks/<session_id> (one
file per session, so two sessions never share a count). The third stop in a row is
allowed, with a `warning` line in the plan ledger, and the count resets. Any allowed
stop resets the count.

Fail open: any error prints nothing and adds one line to hooklog/<date>.log. The
hook never traps the lead or the operator.
"""
import datetime
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "scripts"))

MAX_BLOCKS = 2
REASON = ("Agents are running and no wake-up is set. Start a background `sleep 300` "
          "(or a Monitor) and then end the turn.")
WARNING = "stop allowed with agents out and no wake-up"


def log_failure(error):
    try:
        from oplib.paths import state_root
        folder = state_root() / "hooklog"
        folder.mkdir(parents=True, exist_ok=True)
        day = datetime.date.today().isoformat()
        stamp = datetime.datetime.now().isoformat(timespec="seconds")
        line = f"{stamp} stop: {type(error).__name__}: {error}".replace("\n", " ")
        with open(folder / f"{day}.log", "a", encoding="utf-8", newline="\n") as f:
            f.write(line + "\n")
    except Exception:
        pass


def _types(items) -> set:
    if not isinstance(items, list):
        return set()
    return {i.get("type") for i in items if isinstance(i, dict)}


def needs_wakeup(data: dict) -> bool:
    types = _types(data.get("background_tasks"))
    crons = data.get("session_crons")
    # A missing or odd session_crons is unknown, not empty: do not block on it.
    return ("subagent" in types and not types & {"shell", "monitor"}
            and isinstance(crons, list) and not crons)


def _counter(session_id: str) -> Path:
    from oplib.paths import state_root
    return state_root() / "stopblocks" / session_id


def _read_count(path: Path) -> int:
    try:
        return max(0, int(path.read_text(encoding="utf-8").strip()))
    except Exception:
        return 0


def _reset(path: Path):
    try:
        path.unlink()
    except FileNotFoundError:
        pass


def _warn(plan: dict):
    try:
        from oplib import ledger
        folder = Path(plan["ledger_dir"])
        if not folder.is_absolute() and plan.get("repo"):
            folder = Path(plan["repo"]) / folder
        ledger.append(folder, "warning", "plan", WARNING, plan=plan.get("plan"))
    except Exception as e:
        log_failure(e)


def decide(data: dict):
    """The block reason, or None to allow the stop."""
    import oplib_state
    session_id = data.get("session_id")
    plan = oplib_state.active_plan(session_id)
    if plan is None:
        return None
    counter = _counter(session_id)
    if not needs_wakeup(data):
        _reset(counter)
        return None
    count = _read_count(counter)
    if count >= MAX_BLOCKS:
        _reset(counter)
        _warn(plan)
        return None
    counter.parent.mkdir(parents=True, exist_ok=True)
    counter.write_text(str(count + 1), encoding="utf-8", newline="\n")
    return REASON


def main():
    try:
        import oplib_hook
        data = oplib_hook.read_input()
        if not isinstance(data, dict):
            return
        reason = decide(data)
    except BaseException as e:
        if isinstance(e, (KeyboardInterrupt, SystemExit)):
            raise
        log_failure(e)
        return
    if reason:
        sys.stdout.write(json.dumps({"decision": "block", "reason": reason}))
        sys.stdout.flush()


if __name__ == "__main__":
    main()
