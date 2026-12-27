"""Stop hook: keep the lead going while agents run and no wake-up is set (spec 7.5)."""
import json
import os
import subprocess
import sys

import pytest

from conftest import ROOT

STOP = ROOT / "hooks" / "stop.py"
SUB = {"type": "subagent"}


def run_hook(stdin, local_app_data):
    env = dict(os.environ, LOCALAPPDATA=str(local_app_data))
    r = subprocess.run([sys.executable, str(STOP)], input=stdin, capture_output=True,
                       text=True, env=env)
    assert r.returncode == 0
    return r.stdout


def stop(state_root, session="s1", tasks=(SUB,), crons=(), **extra):
    data = {"session_id": session, "stop_hook_active": False,
            "background_tasks": list(tasks), "session_crons": list(crons), **extra}
    out = run_hook(json.dumps(data), state_root.parent)
    return json.loads(out) if out.strip() else None


def activate(state_root, repo, session="s1", ledger_dir="docs/findings/p"):
    (state_root / "active").mkdir(parents=True, exist_ok=True)
    (repo / ledger_dir).mkdir(parents=True, exist_ok=True)
    (repo / "docs").mkdir(parents=True, exist_ok=True)  # a marker for a missing plan is stale
    (repo / "docs" / "p.md").write_text("# P\nStatus: running\n", encoding="utf-8", newline="\n")
    (state_root / "active" / f"{session}.json").write_text(
        json.dumps({"plan": "docs/p.md", "ledger_dir": ledger_dir, "repo": str(repo)}),
        encoding="utf-8", newline="\n")


def warnings(repo):
    f = repo / "docs/findings/p/ledger.md"
    if not f.exists():
        return []
    return [ln for ln in f.read_text(encoding="utf-8").splitlines() if " | warning | " in ln]


def test_subagent_and_no_timer_blocks(state_root, tmp_repo):
    activate(state_root, tmp_repo)
    out = stop(state_root)
    assert out["decision"] == "block"
    assert "Agents are running and no wake-up is set" in out["reason"]
    assert "sleep 300" in out["reason"]


def test_shell_task_allows(state_root, tmp_repo):
    activate(state_root, tmp_repo)
    assert stop(state_root, tasks=[SUB, {"type": "shell"}]) is None


def test_monitor_task_allows(state_root, tmp_repo):
    activate(state_root, tmp_repo)
    assert stop(state_root, tasks=[SUB, {"type": "monitor"}]) is None


def test_cron_allows(state_root, tmp_repo):
    activate(state_root, tmp_repo)
    assert stop(state_root, crons=[{"id": "c"}]) is None


def test_no_subagent_allows(state_root, tmp_repo):
    activate(state_root, tmp_repo)
    assert stop(state_root, tasks=[]) is None


def test_no_active_plan_allows(state_root, tmp_repo):
    assert stop(state_root) is None
    assert not (state_root / "stopblocks").exists() or not list((state_root / "stopblocks").iterdir())


def test_third_stop_allows_with_warning_then_resets(state_root, tmp_repo):
    activate(state_root, tmp_repo)
    assert stop(state_root)["decision"] == "block"
    assert stop(state_root)["decision"] == "block"
    assert warnings(tmp_repo) == []
    assert stop(state_root) is None
    w = warnings(tmp_repo)
    assert len(w) == 1
    assert "| plan | stop allowed with agents out and no wake-up" in w[0]
    # count was reset: the next two stops block again
    assert stop(state_root)["decision"] == "block"
    assert stop(state_root)["decision"] == "block"
    assert stop(state_root) is None
    assert len(warnings(tmp_repo)) == 2


def test_allowed_stop_resets_count(state_root, tmp_repo):
    activate(state_root, tmp_repo)
    assert stop(state_root)["decision"] == "block"
    assert stop(state_root)["decision"] == "block"
    assert stop(state_root, tasks=[]) is None  # allowed for another reason: reset
    assert stop(state_root)["decision"] == "block"
    assert stop(state_root)["decision"] == "block"
    assert warnings(tmp_repo) == []


def test_two_sessions_keep_separate_counters(state_root, tmp_repo):
    activate(state_root, tmp_repo, "sa", "docs/findings/a")
    activate(state_root, tmp_repo, "sb", "docs/findings/b")
    assert stop(state_root, "sa")["decision"] == "block"
    assert stop(state_root, "sa")["decision"] == "block"
    # session b has its own count: its first stop still blocks
    assert stop(state_root, "sb")["decision"] == "block"
    # session a is at its third stop
    assert stop(state_root, "sa") is None
    assert (tmp_repo / "docs/findings/a/ledger.md").exists()
    assert not (tmp_repo / "docs/findings/b/ledger.md").exists()
    assert stop(state_root, "sb")["decision"] == "block"
    assert stop(state_root, "sb") is None
    assert (state_root / "stopblocks").is_dir()


def test_relative_ledger_dir_resolves_against_repo(state_root, tmp_repo):
    activate(state_root, tmp_repo)
    for _ in range(3):
        stop(state_root)
    assert len(warnings(tmp_repo)) == 1


def test_bad_input_gives_no_output_and_a_log_line(state_root):
    assert run_hook("not json", state_root.parent) == ""
    logs = list((state_root / "hooklog").glob("*.log"))
    assert len(logs) == 1
    assert "stop" in logs[0].read_text(encoding="utf-8")


def test_empty_input_gives_no_output(state_root):
    assert run_hook("", state_root.parent) == ""


def test_bad_active_marker_json_gives_no_output(state_root, tmp_repo):
    (state_root / "active").mkdir(parents=True)
    (state_root / "active" / "s1.json").write_text("{not json", encoding="utf-8")
    assert stop(state_root) is None


def test_marker_that_is_not_an_object_gives_no_output(state_root):
    (state_root / "active").mkdir(parents=True)
    (state_root / "active" / "s1.json").write_text("[1, 2]", encoding="utf-8")
    assert stop(state_root) is None


def test_odd_field_types_give_no_output(state_root, tmp_repo):
    activate(state_root, tmp_repo)
    data = {"session_id": "s1", "background_tasks": "x", "session_crons": 5}
    assert run_hook(json.dumps(data), state_root.parent) == ""
    data = {"session_id": "s1", "background_tasks": [1, None, "subagent"], "session_crons": None}
    assert run_hook(json.dumps(data), state_root.parent) == ""


def test_unwritable_ledger_still_allows_third_stop(state_root, tmp_repo):
    activate(state_root, tmp_repo)
    marker = state_root / "active" / "s1.json"
    marker.write_text(json.dumps({"plan": "docs/p.md", "ledger_dir": str(tmp_repo / "a.txt" / "x"),
                                  "repo": str(tmp_repo)}), encoding="utf-8")
    assert stop(state_root)["decision"] == "block"
    assert stop(state_root)["decision"] == "block"
    assert stop(state_root) is None


def test_crash_in_decision_gives_no_output(state_root, tmp_repo, monkeypatch, capsys):
    sys.path.insert(0, str(ROOT / "hooks"))
    import stop as stop_mod

    def boom(data):
        raise RuntimeError("boom")

    monkeypatch.setattr(stop_mod, "decide", boom)
    monkeypatch.setattr(sys, "stdin", __import__("io").StringIO(json.dumps({"session_id": "s1"})))
    stop_mod.main()
    assert capsys.readouterr().out == ""
    logs = list((state_root / "hooklog").glob("*.log"))
    assert len(logs) == 1
    assert "RuntimeError" in logs[0].read_text(encoding="utf-8")


def test_registered_in_hooks_json():
    cfg = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))
    cmd = cfg["hooks"]["Stop"][0]["hooks"][0]["command"]
    assert cmd == 'python "${CLAUDE_PLUGIN_ROOT}/hooks/stop.py"'
    assert "PreToolUse" in cfg["hooks"]


# ---- phase 2 fix round ----

def test_missing_session_crons_does_not_block(state_root, tmp_repo):
    activate(state_root, tmp_repo)
    data = {"session_id": "s1", "background_tasks": [SUB]}
    assert run_hook(json.dumps(data), state_root.parent) == ""
    assert not (state_root / "stopblocks").exists() or not list((state_root / "stopblocks").iterdir())


def test_null_session_crons_does_not_block(state_root, tmp_repo):
    activate(state_root, tmp_repo)
    data = {"session_id": "s1", "background_tasks": [SUB], "session_crons": None}
    assert run_hook(json.dumps(data), state_root.parent) == ""


def test_empty_session_crons_list_still_blocks(state_root, tmp_repo):
    activate(state_root, tmp_repo)
    assert stop(state_root, crons=[])["decision"] == "block"
