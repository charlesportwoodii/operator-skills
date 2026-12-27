"""Pipe rule: a plain `X | filter` is given back with the output saved to a file first."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from checks.pipe_rewrite import rewrite, top_level_pipes

ENTRY = Path(__file__).resolve().parent.parent / "hooks" / "pretool_shell.py"
F = "C:/t/out.txt"


@pytest.mark.parametrize("cmd,expected", [
    ("cargo test 2>&1 | tail -20", '{ cargo test 2>&1; } > "C:/t/out.txt"; cat "C:/t/out.txt" | tail -20'),
    ("ls -la | head", '{ ls -la; } > "C:/t/out.txt"; cat "C:/t/out.txt" | head'),
    ("cd a && make | grep error | head -5",
     '{ cd a && make; } > "C:/t/out.txt"; cat "C:/t/out.txt" | grep error | head -5'),
    ("ps aux | sort | grep x", '{ ps aux | sort; } > "C:/t/out.txt"; cat "C:/t/out.txt" | grep x'),
    ("git log --grep 'a|b' | head -3",
     '{ git log --grep \'a|b\'; } > "C:/t/out.txt"; cat "C:/t/out.txt" | head -3'),
])
def test_bash_rewrite(cmd, expected):
    assert rewrite(cmd, "Bash", F) == expected


def test_powershell_rewrite():
    assert rewrite("Get-Process | Select-Object -First 5", "PowerShell", F) == \
        'Get-Process > "C:/t/out.txt"; Get-Content "C:/t/out.txt" | Select-Object -First 5'


@pytest.mark.parametrize("cmd", [
    "ls | sort",                      # no filter
    "a | tail\nb",                    # newline
    "cat <<EOF | tail\nx\nEOF",       # heredoc
    "echo $(ls | head)",              # pipe inside $( )
    "a \\| tail",                     # escaped pipe
    "| tail",                         # empty left side
    "a || tail",                      # or, not a pipe
])
def test_not_rewritten(cmd):
    assert rewrite(cmd, "Bash", F) is None


def test_quoted_pipe_ignored():
    assert top_level_pipes("echo 'a | b' | head", "Bash") == [13]


def run_hook(cmd, state_root_dir, tool="Bash", mode="auto"):
    env = dict(os.environ, LOCALAPPDATA=str(state_root_dir))
    payload = {"tool_name": tool, "tool_input": {"command": cmd, "description": "d"},
               "session_id": "s1", "permission_mode": mode}
    p = subprocess.run([sys.executable, str(ENTRY)], input=json.dumps(payload),
                       capture_output=True, text=True, env=env)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)["hookSpecificOutput"] if p.stdout.strip() else None


def test_entry_rewrites_with_no_decision(tmp_path):
    h = run_hook("python -V | head -1", tmp_path)
    assert "permissionDecision" not in h
    new = h["updatedInput"]
    assert new["description"] == "d"  # other fields kept
    assert new["command"].startswith("{ python -V; } > \"")
    assert "| head -1" in new["command"]
    out_file = new["command"].split('"')[1]
    assert out_file in h["additionalContext"]
    assert Path(out_file).parent.is_dir()


def test_entry_rewritten_command_runs(tmp_path):
    h = run_hook("printf 'a\\nb\\nc\\n' | tail -1", tmp_path)
    sys.path.insert(0, str(ENTRY.parent.parent / "scripts"))
    from task_done import _posix_shell
    shell = _posix_shell() or "bash"  # Git Bash on Windows, never WSL's bash
    r = subprocess.run([shell, "-c", h["updatedInput"]["command"]], capture_output=True, text=True)
    assert r.stdout.strip() == "c"


def test_entry_powershell_rewrite(tmp_path):
    h = run_hook("Get-ChildItem | Select-Object -First 2", tmp_path, tool="PowerShell")
    assert h["updatedInput"]["command"].startswith("Get-ChildItem > \"")


@pytest.mark.parametrize("cmd", [
    "git push | tail -1",              # never tier: deny stays
    "a | tail\nb | head",              # not plain: deny stays
    "echo $(ls | head)",
])
def test_entry_keeps_deny(cmd, tmp_path):
    assert run_hook(cmd, tmp_path)["permissionDecision"] == "deny"


def test_entry_old_files_pruned(tmp_path):
    for _ in range(3):
        run_hook("ls | head -1", tmp_path)
    files = list((tmp_path / "sidekick" / "pipeout").glob("*.txt"))
    assert len(files) <= 3
