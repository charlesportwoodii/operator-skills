"""PreToolUse entry for SubagentHandback: a sidekick agent writes its ledger before it reports.

Claude Code tells every subagent to call SubagentHandback as its last step, and accepts one
report only. An agent that hands back first never writes its ledger file, and a SubagentStop
block that comes after the hand-back cannot bring it back. So the check sits on the hand-back
itself: a deny keeps the agent running.

Acts only for `sidekick:*` agents while the session has an active plan. The agent's own
transcript is <folder of transcript_path>/<session_id>/subagents/agent-<agent_id>.jsonl (or
transcript_path itself when it already names the agent's file). Its first user record holds
the `Ledger file: <path>` line, read the same way as subagent_stop. If that file is missing or
does not end with a `Task Completed` line, the hand-back is denied with a reason that names
the path.

Fail open: any error prints nothing and adds one line to hooklog/<date>.log.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "scripts"))

PREFIX = "sidekick:"
REASON = ("Not delivered: write your ledger file first. Put your full report at the end of "
          "{path}, then the line `Task Completed`, then call SubagentHandback again with the same "
          "report. Hand back only when your work is done or you are blocked: a build or test that "
          "is still running is not done, so wait for it. If you are blocked, say so in the report "
          "(what is done, what is left, why).")


def agent_transcript(data: dict) -> Path:
    raw = data.get("transcript_path")
    agent = data.get("agent_id")
    session = data.get("session_id")
    if not isinstance(raw, str) or not raw or not isinstance(agent, str) or not agent:
        raise ValueError("no transcript_path or agent_id")
    path = Path(raw)
    if path.name == f"agent-{agent}.jsonl":
        return path
    return path.parent / str(session) / "subagents" / f"agent-{agent}.jsonl"


def decide(data: dict):
    """The deny reason, or None."""
    import oplib_hook
    import oplib_state
    from subagent_stop import NoLedgerLine, first_prompt, is_complete, ledger_path
    if data.get("tool_name") != "SubagentHandback":
        return None
    kind = data.get("agent_type")
    if not isinstance(kind, str) or not kind.startswith(PREFIX):
        return None
    plan = oplib_state.active_plan(data.get("session_id"))
    if plan is None:
        return None
    try:
        path = ledger_path(first_prompt(str(agent_transcript(data))), plan.get("repo"))
    except (OSError, ValueError, NoLedgerLine) as e:
        oplib_hook.log_failure("pretool_handback", e)
        return None
    if is_complete(path):
        return None
    return REASON.format(path=path)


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
            oplib_hook.log_failure("pretool_handback", e)
        except Exception:
            pass
        return
    if reason:
        import oplib_hook
        oplib_hook.deny(reason)


if __name__ == "__main__":
    main()
