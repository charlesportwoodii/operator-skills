"""Operator-only commands (spec 7.3, 7.8).

check(commands) -> ("deny", reason) | None

Denies a command that RUNS streams.py or `checkpoint.py restore`, or SETS the variable
SIDEKICK_RESTORE. The operator runs these themselves, with /stream-* or /checkpoint-restore.

Run targets that are denied:
  - streams.py as the program (./scripts/streams.py), or as the script argument of
    python, py or another python launcher, or after a runner (timeout, xargs, env,
    Start-Process, find -exec);
  - python -m streams / -m scripts.streams;
  - checkpoint.py restore, and python -m checkpoint restore / -m scripts.checkpoint restore.
SIDEKICK_RESTORE is denied only as an environment setting: a VAR=... prefix, export, set,
setx, env, $env:NAME = ..., Set-Item Env:NAME, [Environment]::SetEnvironmentVariable.
Labels and text are allowed: git grep, git log -S, a commit message, echo, py_compile,
reading the file.

commands comes from oplib_hook.split_commands, so bash -c, pwsh -Command, cmd /c and
$( ) text are already split.

Known limits: python -c "..." that imports streams or sets os.environ; a script the model
writes and then runs; a path built at run time ('stre' + 'ams.py'); a program that reads
SIDEKICK_RESTORE from a file.
"""
import re

from oplib_hook import program_name, strip_prefix_ex
from checks.git_tiers import runner_payload

REASON = "Only the operator runs this, with /stream-* or /checkpoint-restore."
_PYTHON = {"python", "python3", "py", "pythonw", "pypy", "pypy3"}
_WORDS = _PYTHON | {"streams.py", "checkpoint.py"}
_STREAMS_MODULE = re.compile(r"^(?:scripts\.)?streams$", re.I)
_CHECKPOINT_MODULE = re.compile(r"^(?:scripts\.)?checkpoint$", re.I)
_VAR = "SIDEKICK_RESTORE"
_ENV_SETTERS = {"export", "set", "setx", "declare", "typeset", "readonly", "local"}
_PS_SETTERS = {"set-item", "si", "new-item", "ni", "set-content", "sc", "set-variable"}
_PS_ENV_ASSIGN = re.compile(r"^\$\{?env:" + _VAR + r"\}?\s*(?:\+?=|$)", re.I)
_PS_ENV_PATH = re.compile(r"(?:^|[\s:'\"])env:" + _VAR + r"\b", re.I)
# python options that take a value in the next word
_PY_VALUE_OPTS = {"-w", "-x", "-q", "--check-hash-based-pycs"}


def _restore_subcommand(rest: list[str]) -> bool:
    """True when the first word that is not an option or an option value is `restore`."""
    i = 0
    while i < len(rest):
        if rest[i] in ("--repo", "-repo"):
            i += 2
        elif rest[i].startswith("-"):
            i += 1
        else:
            return rest[i] == "restore"
    return False


def _python_target(args: list[str]):
    """('script', name, rest) | ('module', name, rest) | None, for the args of python."""
    i = 0
    while i < len(args):
        a = args[i]
        low = a.lower()
        if a == "-m":
            return ("module", args[i + 1], args[i + 2:]) if i + 1 < len(args) else None
        if a.startswith("-c"):
            return None  # python -c: a known limit
        if low in _PY_VALUE_OPTS:
            i += 2
        elif a.startswith("-"):
            i += 1
        else:
            return "script", program_name(a), args[i + 1:]
    return None


def _sets_restore_var(t: list[str], prog: str) -> bool:
    args = t[1:]
    if prog in _ENV_SETTERS:
        return any(a.split("=", 1)[0].strip("'\"").upper() == _VAR for a in args)
    if _PS_ENV_ASSIGN.match(t[0]) and ("=" in t[0] or (len(t) > 1 and t[1].lstrip("+").startswith("="))):
        return True
    if prog in _PS_SETTERS and any(_PS_ENV_PATH.search(a) for a in args):
        return True
    return False


def _bad(tokens: list[str], depth: int = 0) -> bool:
    t, assigns = strip_prefix_ex(tokens)
    if any(n.upper() == _VAR for n in assigns):
        return True
    if not t:
        return False
    prog, args = program_name(t[0]), t[1:]
    if _sets_restore_var(t, prog):
        return True
    if prog == "streams.py":
        return True
    if prog == "checkpoint.py" and _restore_subcommand(args):
        return True
    if prog in _PYTHON:
        target = _python_target(args)
        if target:
            kind, name, rest = target
            if kind == "script":
                if name == "streams.py":
                    return True
                if name == "checkpoint.py" and _restore_subcommand(rest):
                    return True
            else:
                if _STREAMS_MODULE.match(name):
                    return True
                if _CHECKPOINT_MODULE.match(name) and _restore_subcommand(rest):
                    return True
    if depth < 6:
        payload = runner_payload(tokens, _WORDS)
        if payload and _bad(payload, depth + 1):
            return True
    return False


def _dotnet_set(commands) -> bool:
    """[Environment]::SetEnvironmentVariable('SIDEKICK_RESTORE', ...): the splitter puts the
    call and its arguments in separate commands, so look at all of them."""
    words = [x for tokens in commands for x in tokens]
    return (any("setenvironmentvariable" in x.lower() for x in words)
            and any(_VAR in x.upper() for x in words))


def check(commands, data=None):
    if _dotnet_set(commands) or any(_bad(tokens) for tokens in commands):
        return "deny", REASON
    return None
