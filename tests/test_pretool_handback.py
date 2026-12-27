"""pretool_handback: a sidekick agent's hand-back is denied until its ledger ends Task Completed."""
import json
from pathlib import Path

import pytest

from test_plan_hooks import marker, run

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def env(tmp_path, state_root):
    repo = tmp_path / "my repo"
    ledger_dir = repo / "docs" / "findings" / "small"
    ledger_dir.mkdir(parents=True)
    marker(state_root, "s1", repo, ledger_dir)
    main = tmp_path / "projects" / "s1.jsonl"
    sub = tmp_path / "projects" / "s1" / "subagents"
    sub.mkdir(parents=True)
    main.write_text("", encoding="utf-8")
    ledger = ledger_dir / "reviewer-task-5.md"
    rec = {"type": "user", "message": {"role": "user",
                                       "content": f"Rules card: x.md\nLedger file: {ledger}\n"}}
    (sub / "agent-a1.jsonl").write_text(json.dumps(rec) + "\n", encoding="utf-8")
    return main, ledger


def call(main, agent_type="sidekick:reviewer", agent_id="a1", tool="SubagentHandback",
         session="s1", transcript=None):
    return {"session_id": session, "hook_event_name": "PreToolUse", "tool_name": tool,
            "tool_input": {"message": "Verdict: approved"}, "agent_id": agent_id,
            "agent_type": agent_type, "transcript_path": str(transcript or main)}


def decision(out):
    return json.loads(out)["hookSpecificOutput"] if out else None


def test_missing_ledger_denies(env, state_root):
    main, ledger = env
    h = decision(run("pretool_handback.py", call(main), state_root))
    assert h["permissionDecision"] == "deny"
    assert str(ledger) in h["permissionDecisionReason"]
    assert "Task Completed" in h["permissionDecisionReason"]


def test_ledger_without_completed_denies(env, state_root):
    main, ledger = env
    ledger.write_text("12:00 | read the diff\n", encoding="utf-8")
    assert decision(run("pretool_handback.py", call(main), state_root))["permissionDecision"] == "deny"


def test_completed_ledger_allows(env, state_root):
    main, ledger = env
    ledger.write_text("12:00 | read the diff\nVerdict: approved\nTask Completed\n", encoding="utf-8")
    assert run("pretool_handback.py", call(main), state_root) == ""


def test_agent_transcript_path_given_directly(env, state_root):
    main, ledger = env
    direct = main.parent / "s1" / "subagents" / "agent-a1.jsonl"
    h = decision(run("pretool_handback.py", call(main, transcript=direct), state_root))
    assert h["permissionDecision"] == "deny"


@pytest.mark.parametrize("kind", ["general-purpose", "Explore", None])
def test_other_agents_untouched(env, state_root, kind):
    main, _ = env
    assert run("pretool_handback.py", call(main, agent_type=kind), state_root) == ""


def test_other_tool_untouched(env, state_root):
    main, _ = env
    assert run("pretool_handback.py", call(main, tool="Bash"), state_root) == ""


def test_no_plan_untouched(env, state_root):
    main, _ = env
    assert run("pretool_handback.py", call(main, session="s2"), state_root) == ""


def test_missing_transcript_fails_open_and_logs(env, state_root):
    main, _ = env
    assert run("pretool_handback.py", call(main, agent_id="nobody"), state_root) == ""
    logs = list((state_root / "hooklog").glob("*.log"))
    assert logs and "pretool_handback" in logs[0].read_text(encoding="utf-8")


@pytest.mark.parametrize("raw", ["", "not json", "[]"])
def test_bad_input_no_output(state_root, raw):
    assert run("pretool_handback.py", raw, state_root) == ""


def test_hooks_json_has_handback_matcher():
    data = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
    entries = [e for e in data["PreToolUse"] if e.get("matcher") == "SubagentHandback"]
    assert entries and "pretool_handback.py" in entries[0]["hooks"][0]["command"]
