"""Task 6 hooks: pretool_agent, subagent_stop, posttool_read. Run as the real scripts."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
HOOKS = ROOT / "hooks"
FIXTURE = ROOT / "tests" / "fixtures" / "agent_transcript.jsonl"


def run(script, data, state_root):
    env = dict(os.environ)
    env["LOCALAPPDATA"] = str(state_root.parent)
    raw = data if isinstance(data, str) else json.dumps(data)
    r = subprocess.run([sys.executable, str(HOOKS / script)], input=raw, capture_output=True,
                       text=True, env=env, timeout=20)
    assert r.returncode == 0, r.stderr
    return r.stdout


def marker(state_root, session, repo, ledger_dir, plan="plan.md", with_plan=True):
    """Write a marker. The plan file is written too (a marker for a missing plan is stale),
    unless a plan file is already there."""
    pf = Path(repo) / plan
    if with_plan and not pf.exists():
        pf.parent.mkdir(parents=True, exist_ok=True)
        pf.write_text("# P\nStatus: running\nLedger: l/ledger.md\n", encoding="utf-8", newline="\n")
    d = state_root / "active"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{session}.json").write_text(json.dumps(
        {"plan": str(Path(repo) / plan), "ledger_dir": str(ledger_dir), "repo": str(repo)}),
        encoding="utf-8", newline="\n")


def transcript(tmp_path, ledger_path, name="t.jsonl"):
    p = tmp_path / name
    rec = {"type": "user", "message": {"role": "user", "content": f"Rules card: x.md\nLedger file: {ledger_path}\n"}}
    p.write_text(json.dumps({"type": "summary"}) + "\n" + json.dumps(rec) + "\n", encoding="utf-8", newline="\n")
    return p


def agent_call(session, subagent, prompt, tool="Agent"):
    return {"session_id": session, "tool_name": tool,
            "tool_input": {"subagent_type": subagent, "prompt": prompt}}


def stop_call(session, agent_type, tpath, active=False, agent_id="abc123"):
    return {"session_id": session, "hook_event_name": "SubagentStop", "agent_id": agent_id,
            "agent_type": agent_type, "agent_transcript_path": str(tpath),
            "stop_hook_active": active, "last_assistant_message": "done"}


@pytest.fixture
def plan_env(tmp_path, state_root):
    repo = tmp_path / "my repo"
    ledger_dir = repo / "docs" / "findings" / "small"
    ledger_dir.mkdir(parents=True)
    marker(state_root, "s1", repo, ledger_dir)
    return repo, ledger_dir


# ------------------------------------------------------------------ pretool_agent

GOOD = "Do it.\nRules card: a.md\nLedger file: b.md\n"


def test_agent_no_plan_no_output(state_root):
    assert run("pretool_agent.py", agent_call("s1", "sidekick:impl", "no lines"), state_root) == ""


def test_agent_missing_lines_denied(state_root, plan_env):
    out = json.loads(run("pretool_agent.py", agent_call("s1", "sidekick:impl", "just do it"), state_root))
    h = out["hookSpecificOutput"]
    assert h["permissionDecision"] == "deny"
    assert "Rules card:" in h["permissionDecisionReason"] and "Ledger file:" in h["permissionDecisionReason"]


def test_agent_one_line_missing_denied(state_root, plan_env):
    for prompt in ("Rules card: a.md\n", "Ledger file: b.md\n"):
        out = run("pretool_agent.py", agent_call("s1", "sidekick:impl", prompt), state_root)
        assert json.loads(out)["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_agent_with_both_lines_allowed(state_root, plan_env):
    assert run("pretool_agent.py", agent_call("s1", "sidekick:impl", GOOD), state_root) == ""


def test_agent_task_alias_denied(state_root, plan_env):
    out = run("pretool_agent.py", agent_call("s1", "sidekick:impl", "x", tool="Task"), state_root)
    assert json.loads(out)["hookSpecificOutput"]["permissionDecision"] == "deny"


@pytest.mark.parametrize("kind", ["general-purpose", "Explore", "other:thing", "sidekicks", ""])
def test_agent_other_types_untouched(state_root, plan_env, kind):
    assert run("pretool_agent.py", agent_call("s1", kind, "no lines"), state_root) == ""


def test_agent_other_tool_untouched(state_root, plan_env):
    d = agent_call("s1", "sidekick:impl", "x", tool="Bash")
    assert run("pretool_agent.py", d, state_root) == ""


def test_agent_second_session_without_plan_untouched(state_root, plan_env):
    assert run("pretool_agent.py", agent_call("s2", "sidekick:impl", "x"), state_root) == ""


@pytest.mark.parametrize("raw", ["not json", "[]", "null", "{\"tool_input\": 5}"])
def test_agent_bad_input_no_output(state_root, plan_env, raw):
    assert run("pretool_agent.py", raw, state_root) == ""


# ----------------------------------------------------------------- subagent_stop

def test_stop_no_plan_no_output(tmp_path, state_root):
    t = transcript(tmp_path, tmp_path / "none.md")
    assert run("subagent_stop.py", stop_call("s1", "sidekick:impl", t), state_root) == ""


def test_stop_missing_file_blocks(tmp_path, state_root, plan_env):
    led = tmp_path / "agent.md"
    t = transcript(tmp_path, led)
    out = json.loads(run("subagent_stop.py", stop_call("s1", "sidekick:impl", t), state_root))
    assert out["decision"] == "block"
    assert f"Write your ledger file at {led} and end it with Task Completed" in out["reason"]


def test_stop_file_without_completed_blocks(tmp_path, state_root, plan_env):
    led = tmp_path / "agent.md"
    led.write_text("a line\nTask Completed\nmore work\n", encoding="utf-8", newline="\n")
    t = transcript(tmp_path, led)
    out = json.loads(run("subagent_stop.py", stop_call("s1", "sidekick:impl", t), state_root))
    assert out["decision"] == "block"


@pytest.mark.parametrize("last", ["Task Completed", "**Task Completed**", "Task Completed.",
                                  "2026-12-04T16:05:06 Task Completed", "16:05 | Task Completed"])
def test_stop_completed_passes(tmp_path, state_root, plan_env, last):
    led = tmp_path / "agent.md"
    led.write_text(f"work\n{last}\n\n\n", encoding="utf-8", newline="\n")
    t = transcript(tmp_path, led)
    assert run("subagent_stop.py", stop_call("s1", "sidekick:impl", t), state_root) == ""


def test_stop_relative_path_uses_repo(state_root, plan_env):
    repo, ledger_dir = plan_env
    (ledger_dir / "agent-task-1.md").write_text("x\nTask Completed\n", encoding="utf-8", newline="\n")
    # the static fixture holds the relative path docs/findings/small/agent-task-1.md
    assert run("subagent_stop.py", stop_call("s1", "sidekick:impl", FIXTURE), state_root) == ""
    (ledger_dir / "agent-task-1.md").write_text("x\n", encoding="utf-8", newline="\n")
    out = json.loads(run("subagent_stop.py", stop_call("s1", "sidekick:impl", FIXTURE), state_root))
    assert out["decision"] == "block"
    assert str(repo / "docs" / "findings" / "small" / "agent-task-1.md") in out["reason"]


def test_stop_hook_active_never_blocks_and_warns(tmp_path, state_root, plan_env):
    repo, ledger_dir = plan_env
    t = transcript(tmp_path, tmp_path / "missing.md")
    out = run("subagent_stop.py", stop_call("s1", "sidekick:impl", t, active=True, agent_id="a1b2"), state_root)
    assert out == ""
    text = (ledger_dir / "ledger.md").read_text(encoding="utf-8")
    assert "warning | plan | ledger missing for agent a1b2 (sidekick:impl)" in text


def test_stop_hook_active_with_good_file_no_warning(tmp_path, state_root, plan_env):
    repo, ledger_dir = plan_env
    led = tmp_path / "agent.md"
    led.write_text("Task Completed\n", encoding="utf-8", newline="\n")
    t = transcript(tmp_path, led)
    assert run("subagent_stop.py", stop_call("s1", "sidekick:impl", t, active=True), state_root) == ""
    assert not (ledger_dir / "ledger.md").exists()


@pytest.mark.parametrize("kind", ["general-purpose", "Explore", "other:thing"])
def test_stop_other_agents_untouched(tmp_path, state_root, plan_env, kind):
    t = transcript(tmp_path, tmp_path / "missing.md")
    assert run("subagent_stop.py", stop_call("s1", kind, t), state_root) == ""


def test_stop_unreadable_transcript_no_block_and_logs(tmp_path, state_root, plan_env):
    out = run("subagent_stop.py", stop_call("s1", "sidekick:impl", tmp_path / "nope.jsonl"), state_root)
    assert out == ""
    logs = list((state_root / "hooklog").glob("*.log"))
    assert logs and "subagent_stop" in logs[0].read_text(encoding="utf-8")


def test_stop_no_ledger_line_no_block_and_logs(tmp_path, state_root, plan_env):
    p = tmp_path / "t.jsonl"
    rec = {"type": "user", "message": {"role": "user", "content": [{"type": "text", "text": "hello"}]}}
    p.write_text(json.dumps(rec) + "\n", encoding="utf-8", newline="\n")
    assert run("subagent_stop.py", stop_call("s1", "sidekick:impl", p), state_root) == ""
    assert list((state_root / "hooklog").glob("*.log"))


@pytest.mark.parametrize("raw", ["not json", "[]", "null"])
def test_stop_bad_input_no_output(state_root, plan_env, raw):
    assert run("subagent_stop.py", raw, state_root) == ""


def test_stop_crash_no_output(tmp_path, state_root, plan_env):
    data = stop_call("s1", "sidekick:impl", tmp_path)  # a folder, not a file
    assert run("subagent_stop.py", data, state_root) == ""
    data["agent_transcript_path"] = 5
    assert run("subagent_stop.py", data, state_root) == ""


def test_stop_second_session_not_affected(tmp_path, state_root, plan_env):
    t = transcript(tmp_path, tmp_path / "missing.md")
    assert run("subagent_stop.py", stop_call("s2", "sidekick:impl", t), state_root) == ""
    marker(state_root, "s2", tmp_path, tmp_path / "other ledger", plan="p2.md")
    out = json.loads(run("subagent_stop.py", stop_call("s2", "sidekick:impl", t, active=True), state_root) or "{}")
    assert out == {}
    # the warning went to session 2's ledger dir, not session 1's
    assert (tmp_path / "other ledger" / "ledger.md").exists()
    assert not (plan_env[1] / "ledger.md").exists()


# ----------------------------------------------------------------- posttool_read

def read_call(session, path, tool="Read"):
    return {"session_id": session, "tool_name": tool, "tool_input": {"file_path": str(path)}}


def log_lines(state_root, session):
    """Paths recorded for a session: one file per image in imagereads/<session>/."""
    d = state_root / "imagereads" / session
    if not d.is_dir():
        return []
    return [p.read_text(encoding="utf-8") for p in sorted(d.glob("*.txt"))]


def test_read_image_logged_without_plan(tmp_path, state_root):
    img = tmp_path / "a b" / "shot.png"
    img.parent.mkdir()
    img.write_bytes(b"x")
    assert run("posttool_read.py", read_call("s1", img), state_root) == ""
    assert log_lines(state_root, "s1") == [str(img.resolve())]


@pytest.mark.parametrize("name", ["a.PNG", "a.jpg", "a.JPEG", "a.gif", "a.webp", "a.Bmp"])
def test_read_image_extensions(tmp_path, state_root, name):
    run("posttool_read.py", read_call("s1", tmp_path / name), state_root)
    assert log_lines(state_root, "s1") == [str((tmp_path / name).resolve())]


@pytest.mark.parametrize("name", ["a.txt", "a.png.txt", "png", "a.svg"])
def test_read_non_image_not_logged(tmp_path, state_root, name):
    run("posttool_read.py", read_call("s1", tmp_path / name), state_root)
    assert log_lines(state_root, "s1") == []


def test_read_sessions_do_not_mix(tmp_path, state_root):
    run("posttool_read.py", read_call("s1", tmp_path / "one.png"), state_root)
    run("posttool_read.py", read_call("s2", tmp_path / "two.png"), state_root)
    run("posttool_read.py", read_call("s1", tmp_path / "three.png"), state_root)
    assert sorted(log_lines(state_root, "s1")) == sorted([str((tmp_path / "one.png").resolve()),
                                                          str((tmp_path / "three.png").resolve())])
    assert log_lines(state_root, "s2") == [str((tmp_path / "two.png").resolve())]


def test_read_relative_path_made_absolute(tmp_path, state_root):
    run("posttool_read.py", read_call("s1", "rel.png"), state_root)
    (line,) = log_lines(state_root, "s1")
    assert Path(line).is_absolute() and line.endswith("rel.png")


@pytest.mark.parametrize("raw", ["not json", "[]", "null", json.dumps({"tool_name": "Read"}),
                                 json.dumps({"session_id": "../x", "tool_input": {"file_path": "a.png"}}),
                                 json.dumps({"session_id": "s1", "tool_input": {"file_path": 5}})])
def test_read_bad_input_no_output_no_log(state_root, raw):
    assert run("posttool_read.py", raw, state_root) == ""
    assert not list((state_root / "imagereads").rglob("*.txt"))


def test_read_other_tool_ignored(tmp_path, state_root):
    run("posttool_read.py", read_call("s1", tmp_path / "a.png", tool="Write"), state_root)
    assert log_lines(state_root, "s1") == []


# ------------------------------------------------------------------- hooks.json

def test_hooks_json_entries():
    data = json.loads((HOOKS / "hooks.json").read_text(encoding="utf-8"))["hooks"]
    pre = {e.get("matcher"): e for e in data["PreToolUse"]}
    assert "Bash|PowerShell" in pre and "Agent|Task" in pre
    assert "pretool_agent.py" in pre["Agent|Task"]["hooks"][0]["command"]
    post = {e.get("matcher"): e for e in data["PostToolUse"]}
    assert "posttool_read.py" in post["Read"]["hooks"][0]["command"]
    assert "subagent_stop.py" in data["SubagentStop"][0]["hooks"][0]["command"]
    assert "stop.py" in data["Stop"][0]["hooks"][0]["command"]


# ================================================================ fix round 1

import hashlib
import threading

sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(HOOKS))


def write_plan(repo, status="running", name="plan.md"):
    p = Path(repo) / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(f"# P\nStatus: {status}\nLedger: docs/findings/small/ledger.md\n\n"
                 "## Phase 1: x\n\n### Task 1: a\n\nGoal: g\n", encoding="utf-8", newline="\n")
    return p


# ---- item 1: per-agent stop count

@pytest.mark.parametrize("flag", [None, "true", 1, False, "false", 0])
def test_stop_blocks_once_per_agent_then_allows_and_warns(tmp_path, state_root, plan_env, flag):
    repo, ledger_dir = plan_env
    t = transcript(tmp_path, tmp_path / "missing.md")
    d = stop_call("s1", "sidekick:impl", t, agent_id="ag1")
    if flag is None:
        del d["stop_hook_active"]
    else:
        d["stop_hook_active"] = flag
    truthy = flag in ("true", 1)
    first = run("subagent_stop.py", d, state_root)
    if truthy:
        # a set flag never blocks
        assert first == ""
        return
    assert json.loads(first)["decision"] == "block"
    assert (state_root / "agentstops" / "s1-ag1").exists()
    assert run("subagent_stop.py", d, state_root) == ""
    text = (ledger_dir / "ledger.md").read_text(encoding="utf-8")
    assert "warning | plan | ledger missing for agent ag1 (sidekick:impl)" in text


def test_stop_counts_are_per_agent_and_session(tmp_path, state_root, plan_env):
    t = transcript(tmp_path, tmp_path / "missing.md")
    a = run("subagent_stop.py", stop_call("s1", "sidekick:impl", t, agent_id="a1"), state_root)
    b = run("subagent_stop.py", stop_call("s1", "sidekick:impl", t, agent_id="a2"), state_root)
    assert json.loads(a)["decision"] == "block" and json.loads(b)["decision"] == "block"


def test_stop_complete_ledger_clears_count(tmp_path, state_root, plan_env):
    led = tmp_path / "agent.md"
    t = transcript(tmp_path, led)
    d = stop_call("s1", "sidekick:impl", t, agent_id="ag9")
    assert json.loads(run("subagent_stop.py", d, state_root))["decision"] == "block"
    led.write_text("Task Completed\n", encoding="utf-8", newline="\n")
    assert run("subagent_stop.py", d, state_root) == ""
    assert not (state_root / "agentstops" / "s1-ag9").exists()


# ---- item 2: one file per image; parallel hooks

def test_read_record_is_file_named_by_sha1(tmp_path, state_root):
    img = tmp_path / "x.png"
    run("posttool_read.py", read_call("s1", img), state_root)
    key = hashlib.sha1(os.path.normcase(str(img.resolve())).encode("utf-8")).hexdigest()
    f = state_root / "imagereads" / "s1" / f"{key}.txt"
    assert f.read_text(encoding="utf-8") == str(img.resolve())


def test_read_repeats_dedupe(tmp_path, state_root):
    for _ in range(3):
        run("posttool_read.py", read_call("s1", tmp_path / "x.png"), state_root)
    assert len(log_lines(state_root, "s1")) == 1


def test_read_parallel_20_all_recorded_and_task_done_accepts(tmp_path, state_root, monkeypatch):
    imgs = [tmp_path / f"img{i}.png" for i in range(20)]
    procs = []
    env = dict(os.environ, LOCALAPPDATA=str(state_root.parent))
    for img in imgs:
        procs.append(subprocess.Popen([sys.executable, str(HOOKS / "posttool_read.py")],
                                      stdin=subprocess.PIPE, text=True, env=env))
        procs[-1].stdin.write(json.dumps(read_call("s1", img)))
        procs[-1].stdin.close()
    for p in procs:
        assert p.wait() == 0
    assert len(log_lines(state_root, "s1")) == 20
    monkeypatch.setenv("LOCALAPPDATA", str(state_root.parent))
    import task_done
    seen = task_done._image_reads(["s1"])
    for img in imgs:
        assert task_done._norm(img) in seen


def test_task_done_reads_legacy_log(tmp_path, state_root, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(state_root.parent))
    (state_root / "imagereads").mkdir(parents=True)
    (state_root / "imagereads" / "s1.log").write_text(str(tmp_path / "old.png") + "\n", encoding="utf-8")
    import task_done
    assert task_done._norm(tmp_path / "old.png") in task_done._image_reads(["s1"])


# ---- item 3: marker read retry

def test_marker_empty_then_filled_is_read(tmp_path, state_root, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(state_root.parent))
    repo = tmp_path / "r"
    plan = write_plan(repo)
    d = state_root / "active"
    d.mkdir(parents=True)
    f = d / "s1.json"
    f.write_text("", encoding="utf-8")
    body = json.dumps({"plan": str(plan), "ledger_dir": str(repo / "l"), "repo": str(repo)})
    threading.Timer(0.005, lambda: f.write_text(body, encoding="utf-8")).start()
    import oplib_state
    assert oplib_state.active_plan("s1")["plan"] == str(plan)


def test_marker_empty_stays_empty_is_no_plan(state_root, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(state_root.parent))
    (state_root / "active").mkdir(parents=True)
    (state_root / "active" / "s1.json").write_text("", encoding="utf-8")
    import oplib_state
    assert oplib_state.active_plan("s1") is None


# ---- item 4: stale markers

def test_stale_plan_file_gone_is_no_plan(tmp_path, state_root):
    repo = tmp_path / "gone"
    marker(state_root, "s1", repo, repo / "l", with_plan=False)   # plan.md never written
    assert run("pretool_agent.py", agent_call("s1", "sidekick:impl", "x"), state_root) == ""


@pytest.mark.parametrize("status", ["done", "Done", "done (2026-12-04)", "**done**", "`done`", "doneness"])
def test_plan_status_done_stays_active(tmp_path, state_root, status):
    # the final whole-plan review runs after the last task closes
    repo = tmp_path / "r"
    write_plan(repo, status=status)
    marker(state_root, "s1", repo, repo / "l")
    assert denied(state_root, "no lines")


@pytest.mark.parametrize("status", ["superseded", "Superseded", "SUPERSEDED", "**superseded**",
                                    "`superseded`", "superseded (by plan 2)"])
def test_stale_plan_status_superseded_is_no_plan(tmp_path, state_root, status):
    repo = tmp_path / "r"
    write_plan(repo, status=status)
    marker(state_root, "s1", repo, repo / "l")
    assert run("pretool_agent.py", agent_call("s1", "sidekick:impl", "x"), state_root) == ""
    t = transcript(tmp_path, tmp_path / "missing.md")
    assert run("subagent_stop.py", stop_call("s1", "sidekick:impl", t), state_root) == ""


def test_running_plan_status_is_active(tmp_path, state_root):
    repo = tmp_path / "r"
    write_plan(repo, status="running")
    marker(state_root, "s1", repo, repo / "l")
    assert run("pretool_agent.py", agent_call("s1", "sidekick:impl", "x"), state_root)


@pytest.mark.parametrize("plan", [5, None, ["a"], {"a": 1}, ""])
def test_marker_non_string_plan_is_no_plan(tmp_path, state_root, plan):
    d = state_root / "active"
    d.mkdir(parents=True)
    (d / "s1.json").write_text(json.dumps({"plan": plan, "ledger_dir": "l", "repo": "r"}), encoding="utf-8")
    assert run("pretool_agent.py", agent_call("s1", "sidekick:impl", "x"), state_root) == ""
    t = transcript(tmp_path, tmp_path / "missing.md")
    assert run("subagent_stop.py", stop_call("s1", "sidekick:impl", t), state_root) == ""


# ---- item 5: dispatch lines

def denied(state_root, prompt):
    out = run("pretool_agent.py", agent_call("s1", "sidekick:impl", prompt), state_root)
    return bool(out) and json.loads(out)["hookSpecificOutput"]["permissionDecision"] == "deny"


@pytest.mark.parametrize("prompt", [
    "- Rules card: a.md\n- Ledger file: b.md",
    "* Rules card: a.md\n* Ledger file: b.md",
    "> Rules card: a.md\n> Ledger file: b.md",
    "**Rules card:** a.md\n**Ledger file:** b.md",
    "**Rules card: a.md**\n**Ledger file: b.md**",
    "rules card: a.md\nLEDGER FILE: b.md",
    "go\r\nRules card: a.md\r\nLedger file: b.md\r\n",
    "go\rRules card: a.md\rLedger file: b.md\r",
])
def test_dispatch_tolerant_forms_pass(state_root, plan_env, prompt):
    assert not denied(state_root, prompt)


@pytest.mark.parametrize("prompt", [
    "Rules card:\nLedger file: b.md",
    "Rules card: a.md\nLedger file:   ",
    "Rules card: <path>\nLedger file: b.md",
    "Rules card: a.md\nLedger file: <path>",
    "```\nRules card: a.md\nLedger file: b.md\n```",
    "~~~\nRules card: a.md\nLedger file: b.md\n~~~\nplain text",
])
def test_dispatch_empty_placeholder_or_fenced_denied(state_root, plan_env, prompt):
    assert denied(state_root, prompt)


def test_dispatch_rules_card_line_alone_missing(state_root, plan_env):
    assert denied(state_root, "Ledger file: b.md\n")


def test_dispatch_ledger_file_line_alone_missing(state_root, plan_env):
    assert denied(state_root, "Rules card: a.md\n")


def test_dispatch_line_after_fence_counts(state_root, plan_env):
    assert not denied(state_root, "```\nx\n```\nRules card: a.md\nLedger file: b.md")


def test_stop_takes_first_non_placeholder_ledger_line(tmp_path, state_root, plan_env):
    led = tmp_path / "real.md"
    led.write_text("Task Completed\n", encoding="utf-8", newline="\n")
    p = tmp_path / "t.jsonl"
    rec = {"type": "user", "message": {"role": "user",
           "content": f"Ledger file: <path>\n- Ledger file: {led}\nLedger file: other.md\n"}}
    p.write_text(json.dumps(rec) + "\n", encoding="utf-8", newline="\n")
    assert run("subagent_stop.py", stop_call("s1", "sidekick:impl", p), state_root) == ""


# ---- item 6: session ids

@pytest.mark.parametrize("sid", ["a:b", "a*b", "x" * 129, ".", "..", "a b", "a/b", "", "a\nb"])
def test_hooks_ignore_bad_session_ids(tmp_path, state_root, sid):
    # a marker file cannot be named for these ids; the hooks must still ignore them
    assert run("pretool_agent.py", agent_call(sid, "sidekick:impl", "x"), state_root) == ""
    run("posttool_read.py", read_call(sid, tmp_path / "a.png"), state_root)
    assert not list((state_root / "imagereads").rglob("*.txt")) if (state_root / "imagereads").exists() else True


@pytest.mark.parametrize("sid", ["a.b-c_D1", "x" * 128])
def test_hooks_accept_good_session_ids(tmp_path, state_root, sid):
    run("posttool_read.py", read_call(sid, tmp_path / "a.png"), state_root)
    assert len(log_lines(state_root, sid)) == 1


# ---- item 7: path cleanups

def test_read_path_with_newline_or_nul_skipped(tmp_path, state_root):
    run("posttool_read.py", read_call("s1", str(tmp_path / "a") + "\n" + "b.png"), state_root)
    run("posttool_read.py", read_call("s1", str(tmp_path / "a") + "\x00b.png"), state_root)
    assert log_lines(state_root, "s1") == []


@pytest.mark.skipif(os.name != "nt", reason="drive letters")
def test_read_git_bash_path_converted(state_root):
    run("posttool_read.py", read_call("s1", "/c/Users/someone/pic.png"), state_root)
    (line,) = log_lines(state_root, "s1")
    assert line.lower() == str(Path("C:/Users/someone/pic.png").resolve()).lower()


def test_read_relative_path_uses_input_cwd(tmp_path, state_root):
    d = read_call("s1", "rel.png")
    d["cwd"] = str(tmp_path)
    run("posttool_read.py", d, state_root)
    assert log_lines(state_root, "s1") == [str((tmp_path / "rel.png").resolve())]


def test_stop_relative_ledger_path_dedicated(state_root, plan_env, tmp_path):
    repo, ledger_dir = plan_env
    p = tmp_path / "t.jsonl"
    rec = {"type": "user", "message": {"role": "user", "content": "Ledger file: docs/findings/small/rel.md"}}
    p.write_text(json.dumps(rec) + "\n", encoding="utf-8", newline="\n")
    out = json.loads(run("subagent_stop.py", stop_call("s1", "sidekick:impl", p), state_root))
    assert str(repo / "docs" / "findings" / "small" / "rel.md") in out["reason"]


# ================================================================ fix 2

import time


def test_prompt_many_asterisks_is_fast(state_root, plan_env):
    # in a child process, so a runaway regex fails the test instead of hanging it
    code = ("import sys, time; sys.path.insert(0, sys.argv[1]); import oplib_prompt;"
            "p = '*' * 200 + chr(10) + 'Rules card: a.md' + chr(10) + 'Ledger file: b.md' + chr(10);"
            "t = time.perf_counter();"
            "r = (oplib_prompt.values(p, 'rules card'), oplib_prompt.values(p, 'ledger file'));"
            "print(r, time.perf_counter() - t)")
    out = subprocess.run([sys.executable, "-c", code, str(HOOKS)], capture_output=True, text=True,
                         timeout=20).stdout
    values, secs = out.rsplit(" ", 1)
    assert values == "(['a.md'], ['b.md'])"
    assert float(secs) < 0.5
    # the entry point too, with the divider line made of asterisks, dashes and '>' marks
    for line in ("*" * 200, "* " * 100, "-*>" * 70):
        t0 = time.perf_counter()
        assert run("pretool_agent.py", agent_call("s1", "sidekick:impl", line + "\nRules card: a.md\nLedger file: b.md\n"),
                   state_root) == ""
        assert time.perf_counter() - t0 < 2


def test_stop_third_stop_blocks_again_and_counter_cleared_after_allow(tmp_path, state_root, plan_env):
    t = transcript(tmp_path, tmp_path / "missing.md")
    d = stop_call("s1", "sidekick:impl", t, agent_id="ag7")
    counter = state_root / "agentstops" / "s1-ag7"
    assert json.loads(run("subagent_stop.py", d, state_root))["decision"] == "block"
    assert counter.exists()
    assert run("subagent_stop.py", d, state_root) == ""
    assert not counter.exists()
    assert json.loads(run("subagent_stop.py", d, state_root))["decision"] == "block"
    assert counter.exists()
    assert run("subagent_stop.py", d, state_root) == ""
    assert not counter.exists()


def test_write_marker_retries_while_reader_holds_file(tmp_path):
    import threading
    from oplib import marker as marker_lib
    target = tmp_path / "s1.json"
    target.write_text("{}", encoding="utf-8")
    held = threading.Event()

    def hold():
        with open(target, "rb"):  # an open handle without delete sharing blocks os.replace on Windows
            held.set()
            time.sleep(0.15)

    th = threading.Thread(target=hold)
    th.start()
    held.wait()
    marker_lib.write_marker(target, {"plan": "x"})
    th.join()
    assert json.loads(target.read_text(encoding="utf-8")) == {"plan": "x"}
    assert [f.name for f in tmp_path.iterdir()] == ["s1.json"]


@pytest.mark.parametrize("status,live", [("done", True), ("running", True), ("superseded", False),
                                         ("supersededish", True), ("**Superseded**", False)])
def test_is_live_status_whole_word(tmp_path, status, live):
    from oplib import marker as marker_lib
    repo = tmp_path / "r"
    plan = write_plan(repo, status=status)
    m = {"plan": str(plan), "ledger_dir": str(repo / "l"), "repo": str(repo)}
    assert marker_lib.is_live(m) is live
