"""Permission mode rule: an "ask" gets no hook decision when the mode cannot ask the operator.

Claude Code's own permission flow (the auto-mode check, the dontAsk allowlist) then decides.
"""
import datetime
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import pretool_shell

ENTRY = Path(__file__).resolve().parent.parent / "hooks" / "pretool_shell.py"
CHECKPOINT = Path(__file__).resolve().parent.parent / "scripts" / "checkpoint.py"
ASK_COMMANDS = ["git svn fetch", "git clean -fdx", "gh pr create --fill", "kill 999",
                "gh pr comment 3 --attach shot.png", "gh pr review 3 -c -b x"]
NEVER_COMMANDS = ["git commit -m x", "git push", "gh issue comment 3 -b x"]
ALLOWED_COMMANDS = ["git status", "ls"]
MODES_NO_ASK = ["auto", "bypassPermissions", "dontAsk"]
MODES_ASK = ["default", "plan", "acceptEdits", "other-value", None]


def decide(cmd, mode="missing"):
    data = {"tool_name": "Bash", "tool_input": {"command": cmd}, "session_id": "s1"}
    if mode != "missing":
        data["permission_mode"] = mode
    return pretool_shell.decide(cmd, data)


@pytest.mark.parametrize("mode", MODES_NO_ASK)
@pytest.mark.parametrize("cmd", ASK_COMMANDS)
def test_ask_passes(cmd, mode, state_root):
    assert decide(cmd, mode) == (None, "")


@pytest.mark.parametrize("mode", MODES_NO_ASK)
def test_mixed_never_still_denies(mode, state_root):
    assert decide("gh pr merge 1 && git push", mode)[0] == "deny"


def test_pipe_rule_still_applies(state_root):
    assert decide("gh pr merge 1 | tail -1", "auto") == ("deny", pretool_shell.PIPE_REASON)


@pytest.mark.parametrize("mode", MODES_ASK)
@pytest.mark.parametrize("cmd", ASK_COMMANDS)
def test_ask_stays_ask(cmd, mode, state_root):
    assert decide(cmd, mode)[0] == "ask"


def test_missing_mode_asks(state_root):
    for cmd in ASK_COMMANDS:
        assert decide(cmd)[0] == "ask"


@pytest.mark.parametrize("mode", MODES_NO_ASK + MODES_ASK + ["missing"])
def test_never_stays_deny(mode, state_root):
    for cmd in NEVER_COMMANDS:
        assert decide(cmd, mode)[0] == "deny"


@pytest.mark.parametrize("mode", MODES_NO_ASK + MODES_ASK + ["missing"])
def test_allowed_stays_silent(mode, state_root):
    for cmd in ALLOWED_COMMANDS:
        assert decide(cmd, mode) == (None, "")


CI_READS = [
    "gh run list", "gh run view 5 --log-failed", "gh run watch 5 --exit-status",
    "gh run download 5", "gh pr checks 3 --watch", "gh workflow list", "gh release view v1",
    "gh release download v1", "gh api repos/o/r/actions/runs", "gh api repos/o/r/releases",
]


@pytest.mark.parametrize("mode", MODES_NO_ASK + MODES_ASK + ["missing"])
@pytest.mark.parametrize("cmd", CI_READS)
def test_ci_reads_pass(cmd, mode, state_root):
    assert decide(cmd, mode) == (None, "")


def test_release_flow_passes_in_auto(state_root):
    cmd = "git tag --sort=refname; gh pr merge 3 --squash; gh workflow run release.yml"
    assert decide(cmd, "auto") == (None, "")
    assert decide(cmd, "default")[0] == "ask"


def test_log_line_for_ask_and_deny(state_root):
    decide("git svn fetch", "auto")
    decide("git clean -fdx", "default")
    decide("git clean -fdx")
    decide("git status", "auto")
    log = state_root / "hooklog" / f"{datetime.date.today().isoformat()}.log"
    lines = log.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 3
    assert "auto" in lines[0] and "git svn fetch" in lines[0]
    assert "default" in lines[1] and "git clean -fdx" in lines[1]
    assert "missing" in lines[2]


def test_log_cuts_command_at_80(state_root):
    cmd = "git svn " + "x" * 200
    decide(cmd, "auto")
    log = state_root / "hooklog" / f"{datetime.date.today().isoformat()}.log"
    text = log.read_text(encoding="utf-8")
    assert cmd[:80] in text and cmd[:81] not in text


def test_entry_auto_mode_passes(tmp_path):
    env = dict(os.environ, LOCALAPPDATA=str(tmp_path))
    payload = {"tool_name": "Bash", "tool_input": {"command": "git svn fetch"},
               "session_id": "s1", "permission_mode": "auto"}
    p = subprocess.run([sys.executable, str(ENTRY)], input=json.dumps(payload),
                       capture_output=True, text=True, env=env)
    assert p.returncode == 0, p.stderr
    assert p.stdout.strip() == ""
    logs = list((tmp_path / "sidekick" / "hooklog").glob("*.log"))
    assert logs and "ask->pass" in logs[0].read_text(encoding="utf-8")


def test_presave_runs_in_auto(tmp_repo, tmp_path):
    (tmp_repo / "new.txt").write_text("untracked\n", newline="\n")
    env = dict(os.environ, LOCALAPPDATA=str(tmp_path / "lad"))
    payload = {"tool_name": "Bash", "tool_input": {"command": "git clean -fdx"},
               "session_id": "s1", "permission_mode": "auto", "cwd": str(tmp_repo)}
    p = subprocess.run([sys.executable, str(ENTRY)], input=json.dumps(payload),
                       capture_output=True, text=True, env=env)
    assert p.returncode == 0, p.stderr
    assert p.stdout.strip() == ""
    r = subprocess.run([sys.executable, str(CHECKPOINT), "list", "--repo", str(tmp_repo)],
                       capture_output=True, text=True, env=env)
    assert "before-git-clean" in r.stdout
