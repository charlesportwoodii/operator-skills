"""operator_only: the model may not run streams.py, checkpoint restore, or set SIDEKICK_RESTORE."""
import pytest

import pretool_shell

REASON = "Only the operator runs this, with /stream-* or /checkpoint-restore."

DENIED = [
    "python scripts/streams.py new s1 --branch b",
    "python C:/Users/x/plugin/scripts/streams.py list",
    'python "C:\\Users\\x y\\scripts\\streams.py" end s1',
    "py -3 scripts/streams.py list",
    "python3 -u ./scripts/streams.py list",
    "cd repo && python scripts/streams.py list",
    "./scripts/streams.py list",
    "timeout 5 python scripts/streams.py list",
    "env FOO=1 python scripts/streams.py list",
    "xargs python scripts/streams.py",
    "Start-Process python -ArgumentList 'scripts/streams.py list'",
    "bash -c 'python scripts/streams.py list'",
    'pwsh -Command "python scripts/streams.py list"',
    "python scripts/STREAMS.PY list",
    "python -m scripts.streams list",
    "python scripts/checkpoint.py restore abc123",
    "python scripts/checkpoint.py --repo x restore abc123 a.txt",
    "python scripts/checkpoint.py restore abc --repo x",
    "py scripts\\checkpoint.py restore abc",
    "timeout 5 python scripts/checkpoint.py restore abc",
    "SIDEKICK_RESTORE=1 python scripts/checkpoint.py save x",
    "SIDEKICK_RESTORE=1 ls",
    "export SIDEKICK_RESTORE=1",
    "export SIDEKICK_RESTORE=1; python scripts/checkpoint.py list",
    "$env:SIDEKICK_RESTORE = '1'",
    '$env:SIDEKICK_RESTORE="1"; python scripts/checkpoint.py list',
    "env SIDEKICK_RESTORE=1 python scripts/checkpoint.py list",
    "set SIDEKICK_RESTORE=1",
    "[Environment]::SetEnvironmentVariable('SIDEKICK_RESTORE','1')",
]

DENIED += [
    "./scripts/checkpoint.py restore abc",
    "scripts/checkpoint.py --repo x restore abc",
    "checkpoint.py restore abc",
    "python -m checkpoint restore abc",
    "python -m scripts.checkpoint restore abc --repo x",
    "py -3 -m scripts.checkpoint restore abc",
    "python -m streams list",
    "py -m scripts.streams end s1",
    "setx SIDEKICK_RESTORE 1",
    "Set-Item Env:SIDEKICK_RESTORE 1",
    "$env:SIDEKICK_RESTORE='1'",
    "$env:sidekick_restore = '1'",
    "FOO=1 SIDEKICK_RESTORE=1 python scripts/checkpoint.py list",
    "timeout 5 python -m scripts.checkpoint restore abc",
]

ALLOWED = [
    "python scripts/checkpoint.py save 'task 9'",
    "python scripts/checkpoint.py diff a b --out f.txt",
    "python scripts/checkpoint.py list",
    "python scripts/checkpoint.py show abc123",
    "python scripts/checkpoint.py mark-done",
    "python scripts/checkpoint.py save 'restore point'",
    "python scripts/checkpoint.py save restore",
    "python scripts/task_done.py plan.md 9",
    "cat scripts/streams.py",
    "git add scripts/streams.py",
    "grep SIDEKICK_RESTORE scripts/checkpoint.py",
    "python -m pytest tests/test_streams.py -q",
    "ls",
    "git grep SIDEKICK_RESTORE",
    "git log -S SIDEKICK_RESTORE --oneline",
    "git log --grep=SIDEKICK_RESTORE",
    "echo SIDEKICK_RESTORE",
    "python scripts/checkpoint.py save 'notes about streams.py'",
    "python scripts/checkpoint.py save 'x streams.py'",
    "python -m py_compile scripts/streams.py",
    "python -m checkpoint save x",
    "python -m scripts.checkpoint list",
    "python scripts/task_done.py plan.md 9 --note streams.py",
    "cat hooks/checks/operator_only.py",
    "echo $env:SIDEKICK_RESTORE",
    "python -m pytest tests/test_operator_only.py -q",
]


def decide(cmd):
    return pretool_shell.decide(cmd)


@pytest.mark.parametrize("cmd", DENIED)
def test_denied(cmd):
    kind, reason = decide(cmd)
    assert kind == "deny", cmd
    assert reason == REASON, (cmd, reason)


@pytest.mark.parametrize("cmd", ALLOWED)
def test_allowed(cmd):
    kind, _ = decide(cmd)
    assert kind is None, cmd
