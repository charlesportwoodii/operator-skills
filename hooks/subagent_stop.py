"""SubagentStop entry: a sidekick agent must leave a finished ledger file (spec 7.2).

Acts only for `sidekick:*` agents while the session has an active plan. The agent's first
user message (first "user" record of agent_transcript_path) holds a `Ledger file: <path>`
line; a relative path is read against the repo in the marker. If that file is missing, or
its last non-blank line is not a `Task Completed` line (same rule as liveness, so a leading
time counts), the stop is blocked with a reason that names the path.

Each agent is blocked at most once: the hook keeps its own count in
agentstops/<session>-<agent_id>. The next stop of that agent is allowed. If stop_hook_active
is set the hook never blocks. In both cases it adds
`warning | plan | ledger missing for agent <id> (<type>)` to the plan ledger. A transcript that cannot be read, or that has no
`Ledger file:` line, never blocks; one line goes to hooklog.

Fail open: any error prints nothing and adds one line to hooklog/<date>.log.
"""
import json
import hashlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "scripts"))

PREFIX = "sidekick:"


class NoLedgerLine(Exception):
    pass


def first_prompt(transcript_path) -> str:
    """Text of the first user record of a JSONL transcript."""
    if not isinstance(transcript_path, str) or not transcript_path:
        raise ValueError("no transcript path")
    with open(transcript_path, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if not isinstance(rec, dict) or rec.get("type") != "user":
                continue
            msg = rec.get("message")
            content = msg.get("content") if isinstance(msg, dict) else rec.get("content")
            if isinstance(content, str):
                return content
            if isinstance(content, list):
                return "\n".join(b.get("text", "") for b in content
                                 if isinstance(b, dict) and b.get("type") == "text"
                                 and isinstance(b.get("text"), str))
            return ""
    return ""


def ledger_path(prompt: str, repo) -> Path:
    import oplib_prompt
    found = oplib_prompt.values(prompt, "ledger file")
    if not found:
        raise NoLedgerLine("no usable Ledger file: line in the agent prompt")
    raw = found[0]
    p = Path(raw)
    if not p.is_absolute() and repo:
        p = Path(repo) / p
    return p


def is_complete(path: Path) -> bool:
    from liveness import _ends_completed
    try:
        return _ends_completed(path.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return False


def _warn(plan: dict, data: dict) -> None:
    from oplib import ledger
    folder = Path(plan["ledger_dir"])
    if not folder.is_absolute() and plan.get("repo"):
        folder = Path(plan["repo"]) / folder
    ledger.append(folder, "warning", "plan",
                  f"ledger missing for agent {data.get('agent_id')} ({data.get('agent_type')})",
                  plan=plan.get("plan"))


def _counter(data: dict) -> Path:
    """agentstops/<session>-<agent>: exists once this agent was blocked."""
    from oplib.paths import state_root
    agent = data.get("agent_id")
    name = (agent if oplib_state_valid(agent)
            else hashlib.sha1(str(agent).encode("utf-8")).hexdigest())
    return state_root() / "agentstops" / f"{data.get('session_id')}-{name}"


def _reset(path: Path) -> None:
    try:
        path.unlink()
    except OSError:
        pass


def oplib_state_valid(value) -> bool:
    from oplib import marker
    return marker.valid_session(value)


def decide(data: dict):
    """The block reason, or None."""
    import oplib_hook
    import oplib_state
    kind = data.get("agent_type")
    if not isinstance(kind, str) or not kind.startswith(PREFIX):
        return None
    plan = oplib_state.active_plan(data.get("session_id"))
    if plan is None:
        return None
    try:
        path = ledger_path(first_prompt(data.get("agent_transcript_path")), plan.get("repo"))
    except (OSError, ValueError, NoLedgerLine) as e:
        oplib_hook.log_failure("subagent_stop", e)
        return None
    counter = _counter(data)
    if is_complete(path):
        _reset(counter)
        return None
    flag = data.get("stop_hook_active")
    if flag not in (None, False, "false", 0, ""):
        # the harness says this stop already followed a block: never block again
        _reset(counter)
        _warn(plan, data)
        return None
    if counter.exists():
        _reset(counter)
        _warn(plan, data)
        return None
    counter.parent.mkdir(parents=True, exist_ok=True)
    counter.write_text("1", encoding="utf-8")
    return f"Write your ledger file at {path} and end it with Task Completed"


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
        try:
            import oplib_hook
            oplib_hook.log_failure("subagent_stop", e)
        except Exception:
            pass
        return
    if reason:
        import oplib_hook
        oplib_hook.block(reason)


if __name__ == "__main__":
    main()
