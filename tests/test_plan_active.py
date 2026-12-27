"""scripts/plan_active.py and the pretool_shell.decide carry-over."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "plan_active.py"


def run(args, state_root):
    env = dict(os.environ)
    env["LOCALAPPDATA"] = str(state_root.parent)
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, env=env)


def make_plan(repo, name, ledger="docs/findings/small/ledger.md"):
    text = (ROOT / "tests" / "fixtures" / "plan_lf.md").read_text(encoding="utf-8")
    text = text.replace("docs/findings/small/ledger.md", ledger)
    p = repo / "docs" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="\n")
    return p


def read_marker(state_root, session):
    return json.loads((state_root / "active" / f"{session}.json").read_text(encoding="utf-8"))


def test_start_writes_marker(tmp_repo, state_root):
    plan = make_plan(tmp_repo, "p.md")
    r = run(["start", str(plan), "--session", "s1"], state_root)
    assert r.returncode == 0, r.stderr
    m = read_marker(state_root, "s1")
    assert m == {"plan": str(plan.resolve()),
                 "ledger_dir": str((tmp_repo / "docs" / "findings" / "small").resolve()),
                 "repo": str(tmp_repo.resolve())}
    assert all(Path(v).is_absolute() for v in m.values())


def test_start_same_plan_again_ok(tmp_repo, state_root):
    plan = make_plan(tmp_repo, "p.md")
    assert run(["start", str(plan), "--session", "s1"], state_root).returncode == 0
    assert run(["start", str(plan), "--session", "s1"], state_root).returncode == 0


def test_start_other_plan_same_session_refused(tmp_repo, state_root):
    p1 = make_plan(tmp_repo, "p1.md")
    p2 = make_plan(tmp_repo, "p2.md", ledger="docs/findings/other/ledger.md")
    assert run(["start", str(p1), "--session", "s1"], state_root).returncode == 0
    r = run(["start", str(p2), "--session", "s1"], state_root)
    assert r.returncode != 0
    assert read_marker(state_root, "s1")["plan"] == str(p1.resolve())


def test_start_over_stale_marker_replaces(tmp_repo, state_root):
    p1 = make_plan(tmp_repo, "p1.md")
    p2 = make_plan(tmp_repo, "p2.md", ledger="docs/findings/other/ledger.md")
    assert run(["start", str(p1), "--session", "s1"], state_root).returncode == 0
    p1.unlink()  # the plan of the first marker is gone: the marker is not live
    assert run(["start", str(p2), "--session", "s1"], state_root).returncode == 0
    assert read_marker(state_root, "s1")["plan"] == str(p2.resolve())


def test_two_sessions_two_markers(tmp_repo, state_root):
    p1 = make_plan(tmp_repo, "p1.md")
    p2 = make_plan(tmp_repo, "p2.md", ledger="docs/findings/other/ledger.md")
    assert run(["start", str(p1), "--session", "s1"], state_root).returncode == 0
    assert run(["start", str(p2), "--session", "s2"], state_root).returncode == 0
    assert read_marker(state_root, "s1")["plan"] == str(p1.resolve())
    assert read_marker(state_root, "s2")["plan"] == str(p2.resolve())
    assert run(["end", "--session", "s1"], state_root).returncode == 0
    assert not (state_root / "active" / "s1.json").exists()
    assert (state_root / "active" / "s2.json").exists()


def test_start_missing_plan_or_bad_session(tmp_repo, state_root):
    assert run(["start", str(tmp_repo / "nope.md"), "--session", "s1"], state_root).returncode != 0
    plan = make_plan(tmp_repo, "p.md")
    for bad in ("", "../x", "a/b", "a\\b", ".."):
        assert run(["start", str(plan), "--session", bad], state_root).returncode != 0
    assert not (state_root / "active").exists() or not list((state_root / "active").iterdir())


def test_end_removes_marker_and_prunes(tmp_repo, state_root):
    plan = make_plan(tmp_repo, "p.md")
    run(["start", str(plan), "--session", "s1"], state_root)
    r = run(["end", "--session", "s1"], state_root)
    assert r.returncode == 0, r.stderr
    assert not (state_root / "active" / "s1.json").exists()


def test_end_without_marker_ok(state_root):
    assert run(["end", "--session", "s9"], state_root).returncode == 0


def test_status(tmp_repo, state_root):
    r = run(["status", "--session", "s1"], state_root)
    assert r.returncode == 0 and r.stdout.strip() == "no active plan"
    plan = make_plan(tmp_repo, "p.md")
    run(["start", str(plan), "--session", "s1"], state_root)
    r = run(["status", "--session", "s1"], state_root)
    assert json.loads(r.stdout)["plan"] == str(plan.resolve())
    assert run(["status", "--session", "s2"], state_root).stdout.strip() == "no active plan"


def test_marker_works_with_oplib_state(tmp_repo, state_root, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(state_root.parent))
    plan = make_plan(tmp_repo, "p.md")
    run(["start", str(plan), "--session", "s1"], state_root)
    import oplib_state
    assert oplib_state.active_plan("s1")["plan"] == str(plan.resolve())


# ---------------------------------------------------- carried item: pretool_shell.decide

def test_decide_fills_command_into_data():
    import pretool_shell
    data = {"tool_name": "Bash", "permission_mode": "default"}
    pretool_shell.decide("cargo build 2>&1 | tail -20", data)
    assert data["tool_input"]["command"] == "cargo build 2>&1 | tail -20"


def test_decide_pipe_check_sees_command_when_data_lacks_it():
    import pretool_shell
    kind, _ = pretool_shell.decide("cargo build 2>&1 | tail -20", {"tool_name": "Bash"})
    assert kind == "deny"
    kind, _ = pretool_shell.decide("cargo build 2>&1 | tail -20", {"tool_name": "Bash", "tool_input": {}})
    assert kind == "deny"


def test_decide_keeps_given_command():
    import pretool_shell
    data = {"tool_name": "Bash", "tool_input": {"command": "echo hi"}}
    pretool_shell.decide("echo hi", data)
    assert data["tool_input"]["command"] == "echo hi"


# ================================================================ fix round 1

@pytest.mark.parametrize("sid", ["a:b", "a*b", "x" * 300, ".", "..", "a b", "a/b", "a\nb", "é"])
def test_session_id_charset_refused_cleanly(tmp_repo, state_root, sid):
    plan = make_plan(tmp_repo, "p.md")
    for args in (["start", str(plan), "--session", sid], ["end", "--session", sid],
                 ["status", "--session", sid]):
        r = run(args, state_root)
        assert r.returncode != 0
        assert "Traceback" not in r.stderr


def test_session_id_good_charset_ok(tmp_repo, state_root):
    plan = make_plan(tmp_repo, "p.md")
    assert run(["start", str(plan), "--session", "A.b-c_9"], state_root).returncode == 0


def _put_marker(state_root, session, data):
    d = state_root / "active"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{session}.json").write_text(data if isinstance(data, str) else json.dumps(data),
                                       encoding="utf-8")


@pytest.mark.parametrize("old", [{"plan": 5}, {"plan": None}, {"plan": ["x"]}, "", "not json", "[]"])
def test_start_replaces_broken_marker(tmp_repo, state_root, old):
    plan = make_plan(tmp_repo, "p.md")
    _put_marker(state_root, "s1", old)
    r = run(["start", str(plan), "--session", "s1"], state_root)
    assert r.returncode == 0 and "Traceback" not in r.stderr
    assert read_marker(state_root, "s1")["plan"] == str(plan.resolve())


def test_start_refuses_other_plan_when_first_is_done(tmp_repo, state_root):
    p1 = make_plan(tmp_repo, "p1.md")
    p2 = make_plan(tmp_repo, "p2.md", ledger="docs/findings/other/ledger.md")
    assert run(["start", str(p1), "--session", "s1"], state_root).returncode == 0
    p1.write_text(p1.read_text(encoding="utf-8").replace("Status: running", "Status: done"),
                  encoding="utf-8", newline="\n")
    assert run(["start", str(p2), "--session", "s1"], state_root).returncode != 0


def test_start_replaces_superseded_plan_marker(tmp_repo, state_root):
    p1 = make_plan(tmp_repo, "p1.md")
    p2 = make_plan(tmp_repo, "p2.md", ledger="docs/findings/other/ledger.md")
    assert run(["start", str(p1), "--session", "s1"], state_root).returncode == 0
    p1.write_text(p1.read_text(encoding="utf-8").replace("Status: running", "Status: superseded"),
                  encoding="utf-8", newline="\n")
    assert run(["start", str(p2), "--session", "s1"], state_root).returncode == 0
    assert read_marker(state_root, "s1")["plan"] == str(p2.resolve())


def test_marker_write_is_atomic_no_temp_left(tmp_repo, state_root):
    plan = make_plan(tmp_repo, "p.md")
    run(["start", str(plan), "--session", "s1"], state_root)
    assert [f.name for f in (state_root / "active").iterdir()] == ["s1.json"]


def test_marker_never_read_empty_during_rewrites(tmp_repo, state_root):
    plan = make_plan(tmp_repo, "p.md")
    run(["start", str(plan), "--session", "s1"], state_root)
    import threading
    stop = threading.Event()
    bad = []

    def reader():
        f = state_root / "active" / "s1.json"
        while not stop.is_set():
            try:
                if not f.read_text(encoding="utf-8").strip():
                    bad.append(1)
            except FileNotFoundError:
                bad.append(2)
            except OSError:
                pass

    th = threading.Thread(target=reader)
    th.start()
    for _ in range(15):
        run(["start", str(plan), "--session", "s1"], state_root)
    stop.set()
    th.join()
    assert not bad
