"""Pipe rule: command output is not piped into tail, head, grep and the like."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import pretool_shell
from checks import pipes

ENTRY = Path(__file__).resolve().parent.parent / "hooks" / "pretool_shell.py"
D, N = "deny", None
REASON = "Write the output to a file in the scratchpad, then Read or Grep the file."


@pytest.fixture(autouse=True)
def _isolated_state(state_root):
    """Keep any hooklog writes out of the real state root."""


TABLE = [
    ("cargo build 2>&1 | tail -20", D),
    ("cargo build | head -5", D),
    ("npm test | grep FAIL", D),
    ("ls | Select-String foo", D),
    ("dir | sls foo", D),
    ("Get-ChildItem | Select-Object -First 5", D),
    ("Get-ChildItem | Select-Object -Last 2", D),
    ("Get-ChildItem | Select-Object -first 3", D),
    ("pytest -q 2>&1 | TAIL -3", D),
    ("make && cargo build | tail -3", D),
    ("cargo build | sudo tail -3", D),
    ('bash -c "cargo build | tail -3"', D),
    ('pwsh -Command "cargo build | Select-String err"', D),
    ("if ($true) { cargo build | tail -3 }", D),
    ("cat log.txt | tail -5", N),
    ("type log.txt | findstr x", N),
    ("Get-Content log.txt | Select-String foo", N),
    ("gc log.txt | Select-Object -First 5", N),
    ("cat log.txt | grep x | head -3", N),
    ("cat f | grep x | head", N),
    ("cat f | sort | head -3", N),
    ("Get-Content f | Select-String x | Select-Object -First 3", N),
    ("git status | Select-String x", D),
    ("cargo build 2>&1 | tee log | tail", D),
    ("cat f | grep x; git log | head", D),
    ("Import-Csv f.csv | Select-Object -First 3", N),
    ("ls | xargs tail", D),
    ("cargo build | timeout 5 tail", D),
    ("cat f | xargs tail", N),
    ("ls | select -f 3", D),
    ("ls | select -l 3", D),
    ("ls | Select-Object -F 3", D),
    ("ls | Select-Object -L 3", D),
    ("ls | Select-Object -Skip 3", N),
    ("npm test | egrep FAIL", D),
    ("npm test | fgrep FAIL", D),
    ("cargo build | rg err", D),
    ("dir | findstr x", D),
    ("cargo build | Select-Object Name", N),
    ("cargo build | sort", N),
    ("cargo build > out.txt", N),
    ("tail -20 build.log", N),
    ("grep foo file.txt", N),
    ('echo "a | tail -1"', N),
    ("echo 'a | grep b'", N),
    ('git log --grep "x | head"', N),
    ("cargo build || tail -3", N),
    ("cargo build; tail -3 x.log", N),
]


@pytest.mark.parametrize("cmd,expected", TABLE)
def test_pipe_table(cmd, expected):
    assert pretool_shell.decide(cmd)[0] == expected


def test_reason():
    assert pretool_shell.decide("cargo build 2>&1 | tail -20") == ("deny", REASON)


def test_check_function():
    assert pipes.check("cargo build | tail") == ("deny", REASON)
    assert pipes.check("cat x | tail") is None


def test_heredoc_body_is_data():
    assert pretool_shell.decide("cat <<'EOF'\nfoo | tail -1\nEOF")[0] is None


# --- entry point as a subprocess, PowerShell syntax ---

def run_hook(cmd, tmp_path, tool="PowerShell"):
    env = dict(os.environ, LOCALAPPDATA=str(tmp_path))
    payload = {"tool_name": tool, "tool_input": {"command": cmd}, "session_id": "s1"}
    p = subprocess.run([sys.executable, str(ENTRY)], input=json.dumps(payload),
                       capture_output=True, text=True, env=env)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)["hookSpecificOutput"] if p.stdout.strip() else None


def test_entry_select_string_rewritten(tmp_path):
    # a plain pipe into a filter is given back with the output saved first (pipe_rewrite)
    out = run_hook("cargo build 2>&1 | Select-String error", tmp_path)
    assert "permissionDecision" not in out
    assert "| Select-String error" in out["updatedInput"]["command"]


def test_entry_not_plain_still_denied(tmp_path):
    out = run_hook("cargo build | Select-String error\ncargo test | Select-String x", tmp_path)
    assert out["permissionDecision"] == "deny"
    assert out["permissionDecisionReason"] == REASON


def test_entry_select_object_first_rewritten(tmp_path):
    out = run_hook("Get-Process | Select-Object -First 5", tmp_path)
    assert out["updatedInput"]["command"].startswith("Get-Process > ")


def test_entry_get_content_silent(tmp_path):
    assert run_hook("Get-Content 'C:\\My Dir\\log.txt' | Select-String foo", tmp_path) is None


def test_entry_quoted_pipe_silent(tmp_path):
    assert run_hook('Write-Output "a | tail -1"', tmp_path) is None
