"""Kill rule: kills by name are denied; PIDs outside the launched list ask."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import pretool_shell
from oplib_state import active_plan

ENTRY = Path(__file__).resolve().parent.parent / "hooks" / "pretool_shell.py"
D, A, N = "deny", "ask", None


def make_plan(state_root, session="s1", pids="4242\n# note\n\n5151\n"):
    ledger = state_root.parent / "ledger dir"
    ledger.mkdir(parents=True, exist_ok=True)
    if isinstance(pids, bytes):
        (ledger / "launched-pids.txt").write_bytes(pids)
    else:
        (ledger / "launched-pids.txt").write_text(pids, newline="\n")
    (state_root / "active").mkdir(parents=True, exist_ok=True)
    plan_file = ledger / "p.md"  # a marker for a missing plan is stale
    plan_file.write_text("# P\nStatus: running\n", newline="\n")
    (state_root / "active" / f"{session}.json").write_text(json.dumps(
        {"plan": str(plan_file), "ledger_dir": str(ledger), "repo": "r"}), newline="\n")
    return ledger


def decide(cmd, session="s1"):
    data = {"tool_name": "Bash", "tool_input": {"command": cmd}, "session_id": session}
    return pretool_shell.decide(cmd, data)


TABLE = [
    # by name: deny
    ("taskkill /IM javaw.exe", D),
    ("taskkill /F /IM javaw.exe /T", D),
    ("Stop-Process -Name javaw", D),
    ("Stop-Process -ProcessName javaw -Force", D),
    ("Get-Process javaw | Stop-Process", D),
    ("Get-Process javaw | Stop-Process -Force", D),
    ("pkill java", D),
    ("killall java", D),
    ("wmic process where name='javaw.exe' delete", D),
    ("Get-CimInstance Win32_Process | Invoke-CimMethod -MethodName Terminate", D),
    ("Get-WmiObject Win32_Process | Invoke-WmiMethod -Name Terminate", D),
    ("pwsh -Command \"Stop-Process -Name javaw\"", D),
    # PIDs in the list: no opinion
    ("taskkill /PID 4242", N),
    ("taskkill /F /T /PID 4242", N),
    ("taskkill /pid 4242 /pid 5151", N),
    ("taskkill -PID 4242", N),
    ("Stop-Process -Id 4242", N),
    ("Stop-Process -Id 4242,5151 -Force", N),
    ("Stop-Process 4242", N),
    ("kill 4242", N),
    ("kill -9 4242 5151", N),
    ("cd x && kill 4242", N),
    # PIDs not in the list: ask
    ("taskkill /PID 999", A),
    ("taskkill /F /PID 4242 /PID 999", A),
    ("Stop-Process -Id 4242,999", A),
    ("Stop-Process -Id $p", A),
    ("kill 999", A),
    ("kill -9 999", A),
    ("kill -s KILL 999", A),
    # kills inside runners
    ("xargs pkill java", D),
    ("timeout 5 pkill java", D),
    ("pgrep java | xargs kill", D),
    ("echo 999 | xargs kill -9", D),
    ('Start-Process taskkill -ArgumentList "/IM java.exe"', D),
    ("start /b taskkill /IM java.exe", D),
    ("find . -exec pkill java ;", D),
    (r"find . -exec pkill java \;", D),
    ("xargs kill 4242", N),
    ("timeout 5 kill 999", A),
    # a kill word that is only data for the runner's command: no opinion
    (r"find . -name '*.py' -exec grep -l kill {} \;", N),
    ("timeout 5 cargo test kill", N),
    ("timeout 5 git log --grep kill", N),
    ("xargs grep kill", N),
    ("xargs -n1 echo kill", N),
    ("xargs ls kill", N),
    ("timeout 5 grep kill f", N),
    ("xargs -n 1 kill", D),
    # flags with values are not pids
    ("Stop-Process -Id 4242 -Force -ErrorAction SilentlyContinue", N),
    ("Stop-Process -Id 4242 -ErrorVariable ev -WarningAction Ignore -OutVariable o", N),
    ("Stop-Process -Id 4242 -ea SilentlyContinue", N),
    ("Stop-Process -Id 4242 -Confirm:$false", N),
    ("Stop-Process -Id 999 -ErrorAction Stop", A),
    # colon forms, abbreviations, pipeline variables
    ("Stop-Process -Id:4242", N),
    ("taskkill /PID:4242", N),
    ("Stop-Process -Id:999", A),
    ("Stop-Process -n java", D),
    ("kill -n 9 4242", N),
    ("Get-Process java | % { Stop-Process -Id $_.Id }", D),
    ("Get-Process java | ForEach-Object { Stop-Process -Id $_.Id -Force }", D),
    ("ForEach-Object { Stop-Process $_ }", D),
    ("ForEach-Object { taskkill /PID $PSItem.Id }", D),
    # remote machine, tskill
    ("taskkill /S host /PID 4242", A),
    ("taskkill /S host /IM java.exe", D),
    ("tskill java", D),
    ("tskill 4242", N),
    ("tskill 999", A),
    # not kills
    ("echo taskkill /IM x", N),
    ("ls", N),
    ("Get-Process javaw", N),
    ("git status", N),
]


@pytest.mark.parametrize("cmd,expected", TABLE)
def test_kill_table(cmd, expected, state_root):
    make_plan(state_root)
    assert decide(cmd)[0] == expected


def test_ask_names_unknown_pids_only(state_root):
    make_plan(state_root)
    kind, reason = decide("taskkill /PID 4242 /PID 999 /PID 888")
    assert kind == "ask"
    assert "999" in reason and "888" in reason and "4242" not in reason


def test_no_active_plan_asks(state_root):
    assert decide("taskkill /PID 4242")[0] == A
    assert decide("kill 4242")[0] == A
    assert decide("taskkill /IM x")[0] == D


def test_other_sessions_marker_asks(state_root):
    make_plan(state_root, session="other")
    assert decide("taskkill /PID 4242", session="s1")[0] == A
    assert decide("taskkill /PID 4242", session="other")[0] == N


def test_missing_session_id_asks(state_root):
    make_plan(state_root)
    assert pretool_shell.decide("kill 4242", {"tool_name": "Bash",
            "tool_input": {"command": "kill 4242"}})[0] == A


def test_bad_json_marker(state_root):
    (state_root / "active").mkdir(parents=True)
    (state_root / "active" / "s1.json").write_text("{not json", newline="\n")
    assert active_plan("s1") is None
    assert decide("kill 4242")[0] == A


def test_marker_not_a_dict_or_no_ledger(state_root):
    (state_root / "active").mkdir(parents=True)
    (state_root / "active" / "s1.json").write_text("[1]", newline="\n")
    assert active_plan("s1") is None
    (state_root / "active" / "s1.json").write_text(json.dumps(
        {"plan": "p", "ledger_dir": str(state_root / "nowhere"), "repo": "r"}), newline="\n")
    assert decide("kill 4242")[0] == A  # list file missing: no PID is known


def test_active_plan_reads_marker(state_root):
    ledger = make_plan(state_root)
    plan = active_plan("s1")
    assert plan["plan"] == str(ledger / "p.md") and plan["repo"] == "r"
    assert active_plan("nope") is None


# --- entry point as a subprocess, PowerShell syntax ---

def run_hook(cmd, state_root_dir, tool="PowerShell", session="s1"):
    env = dict(os.environ, LOCALAPPDATA=str(state_root_dir))
    payload = {"tool_name": tool, "tool_input": {"command": cmd}, "session_id": session}
    p = subprocess.run([sys.executable, str(ENTRY)], input=json.dumps(payload),
                       capture_output=True, text=True, env=env)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)["hookSpecificOutput"] if p.stdout.strip() else None


def test_entry_get_process_pipe_denied(tmp_path):
    out = run_hook("Get-Process javaw | Stop-Process -Force", tmp_path)
    assert out["permissionDecision"] == "deny"


def test_entry_unknown_pid_asks(tmp_path):
    out = run_hook("Stop-Process -Id 777 -Force", tmp_path)
    assert out["permissionDecision"] == "ask" and "777" in out["permissionDecisionReason"]


def test_entry_known_pid_silent(tmp_path):
    root = tmp_path / "sidekick"
    make_plan(root)
    assert run_hook("Stop-Process -Id 4242,5151", tmp_path) is None


def test_entry_taskkill_by_name_denied(tmp_path):
    out = run_hook("if ($true) { taskkill /F /IM javaw.exe }", tmp_path)
    assert out["permissionDecision"] == "deny"




@pytest.mark.parametrize("data", [
    "\ufeff4242\r\n5151\r\n".encode("utf-8"),
    "4242\r\n5151\r\n".encode("utf-16"),
    "4242\r\n5151\r\n".encode("utf-16-le"),
], ids=["utf8-bom", "utf16-bom", "utf16-no-bom"])
def test_launched_pids_encodings(state_root, data):
    make_plan(state_root, pids=data)
    assert decide("kill 4242 5151")[0] == N
    assert decide("kill 999")[0] == A
