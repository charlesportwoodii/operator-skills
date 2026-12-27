"""PreToolUse entry for the Bash and PowerShell tools.

Every check is a function check(commands, data) that returns None (no opinion)
or a pair ("deny" | "ask", reason). The entry acts on the strictest result.
Add new checks to CHECKS. A check in FAIL_CLOSED that crashes denies a command
that holds the word git or gh; any other crashing check is only logged.

Parse safety: if splitting fails, retry with a lenient parse (an unmatched quote
runs to the end of the text). Deny only if the lenient result is never or ask,
or if nothing parses and the raw text holds the word git or gh. Otherwise print
nothing and log one line. Everything, imports included, sits inside this net.

Permission mode: modes auto, bypassPermissions and dontAsk cannot show an "ask" to the
operator. In those modes the hook gives no decision for a final "ask", and Claude Code's
own permission flow decides (the auto-mode check, the dontAsk allowlist). A "deny" (commit,
push, tag, posting as the operator) stays a deny in every mode. Other modes keep "ask". Each
ask, or ask that passes, adds one line to <state_root>/hooklog/<date>.log.

Checkpoint before a wipe: when the command is not denied and holds a git command that
throws away working-tree changes (checks/presave.py), main() saves a checkpoint first.
If that save fails, the command is denied.

Pipe rewrite: when the only objection is the pipe rule, main() gives the command back with
the output saved to a file first (checks/pipe_rewrite.py) and a note naming the file, with no
permission decision. The new text must pass every check again, or the deny stays.
"""
import datetime
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "scripts"))
GIT_WORD = re.compile(r"\b(git|gh)\b")
PARSE_REASON = "hook could not parse; run it yourself"
NO_ASK_MODES = ("auto", "bypassPermissions", "dontAsk")
PIPE_REASON = "Write the output to a file in the scratchpad, then Read or Grep the file."


def check_git_tiers(commands, data):
    from checks import git_tiers
    result = None
    for tokens in commands:
        tier = git_tiers.classify(tokens)
        if tier == "never":
            return "deny", git_tiers.never_reason(tokens)
        if tier == "ask" and result is None:
            result = ("ask", git_tiers.ask_reason(tokens))
    return result


def check_kills(commands, data):
    from checks import kills
    return kills.check(commands, (data or {}).get("session_id"))


def check_pipes(commands, data):
    from checks import pipes
    command = ((data or {}).get("tool_input") or {}).get("command")
    if not isinstance(command, str):
        return None
    try:
        return pipes.check(command)
    except ValueError:
        return pipes.check(command, lenient=True)


def check_operator_only(commands, data):
    from checks import operator_only
    return operator_only.check(commands, data)


CHECKS = [check_git_tiers, check_kills, check_pipes, check_operator_only]
FAIL_CLOSED = {check_git_tiers}


def log_failure(error):
    try:
        from oplib.paths import state_root
        folder = state_root() / "hooklog"
        folder.mkdir(parents=True, exist_ok=True)
        day = datetime.date.today().isoformat()
        stamp = datetime.datetime.now().isoformat(timespec="seconds")
        line = f"{stamp} pretool_shell: {type(error).__name__}: {error}".replace("\n", " ")
        with open(folder / f"{day}.log", "a", encoding="utf-8", newline="\n") as f:
            f.write(line + "\n")
    except Exception:
        pass


def _strictest(decisions):
    for kind in ("deny", "ask"):
        for k, reason in decisions:
            if k == kind:
                return k, reason
    return None, ""


def _run_checks(commands, data, raw):
    decisions = []
    for check in CHECKS:
        try:
            r = check(commands, data)
        except Exception as e:
            log_failure(e)
            if check in FAIL_CLOSED and GIT_WORD.search(raw):
                decisions.append(("deny", PARSE_REASON))
            continue
        if r:
            decisions.append(r)
    return _strictest(decisions)


def log_ask(mode, command, passed):
    try:
        from oplib.paths import state_root
        folder = state_root() / "hooklog"
        folder.mkdir(parents=True, exist_ok=True)
        day = datetime.date.today().isoformat()
        stamp = datetime.datetime.now().isoformat(timespec="seconds")
        what = "ask->pass" if passed else "ask"
        text = " ".join(command[:80].split())
        line = f"{stamp} pretool_shell: {what} permission_mode={mode} command={text}"
        with open(folder / f"{day}.log", "a", encoding="utf-8", newline="\n") as f:
            f.write(line + "\n")
    except Exception:
        pass


def apply_permission_mode(kind, reason, command, data):
    """In a mode that cannot ask the operator, an ask gets no hook decision: Claude Code's
    own permission flow (the auto-mode check, the dontAsk allowlist) decides."""
    if kind != "ask":
        return kind, reason
    mode = data.get("permission_mode") if isinstance(data, dict) and "permission_mode" in data \
        else "missing"
    passed = mode in NO_ASK_MODES
    log_ask(mode, command, passed)
    if passed:
        return None, ""
    return kind, reason


def decide(command: str, data: dict | None = None):
    """Return (None | "deny" | "ask", reason) for a shell command string."""
    data = data or {"tool_name": "Bash", "tool_input": {"command": command}}
    # every check must see the same command: fill it in when data lacks it
    if not isinstance(data.get("tool_input"), dict):
        data["tool_input"] = {}
    data["tool_input"].setdefault("command", command)
    kind, reason = _decide(command, data)
    return apply_permission_mode(kind, reason, command, data)


def _decide(command: str, data: dict):
    try:
        import oplib_hook
        try:
            commands = oplib_hook.split_commands(command)
        except Exception as e:
            log_failure(e)
            commands = oplib_hook.split_commands(command, lenient=True)
            # a quote that runs to the end can swallow later lines: read each line too
            for line in command.splitlines():
                try:
                    commands.extend(oplib_hook.split_commands(line, lenient=True))
                except Exception:
                    pass
            kind, _ =_run_checks(commands, data, command)
            if kind:
                return "deny", PARSE_REASON
            return None, ""
        return _run_checks(commands, data, command)
    except Exception as e:  # parse or import failure
        log_failure(e)
        if GIT_WORD.search(command):
            return "deny", PARSE_REASON
        return None, ""


def presave(command: str, data: dict):
    """Save a checkpoint before a git command that throws away working-tree changes.
    Returns None, or ("deny", reason) when the save failed. A crash in finding the
    targets is logged and lets the command run: it must not block all git."""
    try:
        import oplib_hook
        from checks import presave as ps
        try:
            commands = oplib_hook.split_commands(command)
        except ValueError:
            commands = oplib_hook.split_commands(command, lenient=True)
        found = ps.targets(commands, data.get("cwd") or os.getcwd())
    except Exception as e:
        log_failure(e)
        return None
    for folder, label in found:
        error = ps.save(folder, label)
        if error:
            return "deny", ps.fail_reason(error)
    return None


PIPEOUT_KEEP = 50


def pipe_output_file(tool: str) -> str:
    """A new file under <state_root>/pipeout for a rewritten pipe; keeps the newest files only."""
    import time
    from oplib.paths import state_root
    folder = state_root() / "pipeout"
    folder.mkdir(parents=True, exist_ok=True)
    old = sorted(folder.glob("*.txt"), key=lambda p: p.stat().st_mtime)
    for p in old[:max(0, len(old) - PIPEOUT_KEEP + 1)]:
        try:
            p.unlink()
        except OSError:
            pass
    path = folder / f"{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}.txt"
    return path.as_posix() if tool == "Bash" else str(path)


def try_pipe_rewrite(cmd: str, data: dict):
    """When the pipe rule is the only objection, the hook output that gives the command back
    with the output saved to a file first, or None. It sets no permission decision: the
    normal permission flow (rules, auto mode) still judges the call."""
    try:
        from checks import pipes, pipe_rewrite
        tool = data.get("tool_name")
        out_file = pipe_output_file(tool)
        new = pipe_rewrite.rewrite(cmd, tool, out_file)
        if not new:
            return None
        check = dict(data, tool_input=dict(data.get("tool_input") or {}, command=new))
        if decide(new, check) != (None, ""):
            return None
        if presave(new, check):
            return None
        return {"hookEventName": "PreToolUse",
                "updatedInput": check["tool_input"],
                "additionalContext": (
                    f"The hook ran your command as: {new}  The full output is in {out_file}. "
                    "Read or Grep that file for more instead of running the command again. "
                    "Next time, send output to a file yourself.")}
    except Exception as e:
        log_failure(e)
        return None


def main():
    raw = ""
    try:
        raw = sys.stdin.read()
        data = json.loads(raw)
        if data.get("tool_name") not in ("Bash", "PowerShell"):
            return
        cmd = (data.get("tool_input") or {}).get("command")
        if not isinstance(cmd, str) or not cmd.strip():
            return
        raw = cmd
        kind, reason = decide(cmd, data)
        if kind == "deny" and reason == PIPE_REASON:
            out = try_pipe_rewrite(cmd, data)
            if out:
                sys.stdout.write(json.dumps({"hookSpecificOutput": out}))
                sys.stdout.flush()
                return
        if kind != "deny":
            kind, reason = presave(cmd, data) or (kind, reason)
    except Exception as e:
        log_failure(e)
        kind, reason = ("deny", PARSE_REASON) if GIT_WORD.search(raw) else (None, "")
    if kind:
        sys.stdout.write(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": kind,
            "permissionDecisionReason": reason}}))
        sys.stdout.flush()


if __name__ == "__main__":
    main()
