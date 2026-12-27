"""PreToolUse entry for the Agent tool (matcher Agent|Task).

While a plan is active for the session, a dispatch of a `sidekick:*` agent must carry a
line starting `Rules card:` and a line starting `Ledger file:` in its prompt, each with a
real value (bullets, bold and any case are fine; code fences and `<placeholder>` values do not
count); otherwise it
is denied. Other agent types and sessions without a plan are never touched.

Fail open: any error prints nothing and adds one line to hooklog/<date>.log.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "scripts"))

PREFIX = "sidekick:"
REASON = ("A plan is active. Start the prompt of a {kind} agent with two lines: "
          "`Rules card: <path>` and `Ledger file: <path>`. Missing: {missing}.")


def decide(data: dict):
    """The deny reason, or None."""
    import oplib_state
    if data.get("tool_name") not in ("Agent", "Task"):
        return None
    tin = data.get("tool_input")
    if not isinstance(tin, dict):
        return None
    kind = tin.get("subagent_type")
    if not isinstance(kind, str) or not kind.startswith(PREFIX):
        return None
    if oplib_state.active_plan(data.get("session_id")) is None:
        return None
    prompt = tin.get("prompt")
    prompt = prompt if isinstance(prompt, str) else ""
    import oplib_prompt
    missing = [name for name, key in (("Rules card:", "rules card"), ("Ledger file:", "ledger file"))
               if not oplib_prompt.values(prompt, key)]
    if not missing:
        return None
    return REASON.format(kind=PREFIX.rstrip(":"), missing=" and ".join(missing))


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
            oplib_hook.log_failure("pretool_agent", e)
        except Exception:
            pass
        return
    if reason:
        import oplib_hook
        oplib_hook.deny(reason)


if __name__ == "__main__":
    main()
