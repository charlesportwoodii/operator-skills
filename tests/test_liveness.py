"""liveness: which dispatched agents are alive, dead or finished (spec 7.5)."""
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone

import pytest

from conftest import ROOT

import liveness

NOW = datetime(2026, 12, 4, 12, 0, 0, tzinfo=timezone.utc)
A = "a" * 17
B = "b1" * 8 + "c"
C = "0123456789abcdef0"


def ts(minutes_ago):
    return (NOW - timedelta(minutes=minutes_ago)).timestamp()


def iso(minutes_ago):
    return (NOW - timedelta(minutes=minutes_ago)).isoformat(timespec="seconds")


@pytest.fixture
def led(tmp_path, monkeypatch):
    d = tmp_path / "led ger"
    d.mkdir()
    (tmp_path / "roots").mkdir()
    monkeypatch.setenv("SIDEKICK_TRANSCRIPT_ROOTS", str(tmp_path / "roots"))
    return d


def write_ledger(d, lines):
    (d / "ledger.md").write_text("# Ledger: p\n" + "\n".join(lines) + "\n",
                                 encoding="utf-8", newline="\n")


def dispatch(minutes_ago, agent, scope="task 5", role="implementer", box="15"):
    return f"{iso(minutes_ago)} | dispatch | {scope} | {role} {agent} sonnet, time box {box} min"


def agent_file(d, name, text, minutes_ago):
    f = d / name
    f.write_text(text, encoding="utf-8", newline="\n")
    os.utime(f, (ts(minutes_ago), ts(minutes_ago)))
    return f


def report(d):
    return liveness.report(d, now=NOW)


def test_alive_when_file_changed_within_box(led):
    write_ledger(led, [dispatch(30, A)])
    agent_file(led, "implementer-task-5.md", "work\n", 5)
    assert report(led) == [f"{A} implementer task 5 alive 5"]


def test_dead_when_quiet_past_box(led):
    write_ledger(led, [dispatch(60, A)])
    agent_file(led, "implementer-task-5.md", "work\n", 20)
    assert report(led) == [f"{A} implementer task 5 dead 20"]


def test_finished_when_file_ends_with_task_completed(led):
    write_ledger(led, [dispatch(60, A)])
    agent_file(led, "implementer-task-5.md", "work\nTask Completed\n\n\n", 30)
    assert report(led) == [f"{A} implementer task 5 finished 30"]


def test_expect_note_widens_the_box(led):
    write_ledger(led, [dispatch(120, A)])
    agent_file(led, "implementer-task-5.md", "x\nexpect 40 min\n", 50)
    assert report(led) == [f"{A} implementer task 5 alive 50"]


def test_expect_note_not_quiet_enough_is_dead(led):
    write_ledger(led, [dispatch(120, A)])
    agent_file(led, "implementer-task-5.md", "x\nexpect 40 min\n", 61)
    assert report(led)[0].endswith("dead 61")


def test_last_expect_note_wins(led):
    write_ledger(led, [dispatch(120, A)])
    agent_file(led, "implementer-task-5.md", "expect 60 min\nexpect 10 min\n", 20)
    assert report(led)[0].endswith("dead 20")  # 10 * 1.5 = 15, floor 15


def test_box_never_below_dispatch_box_or_15(led):
    write_ledger(led, [dispatch(120, A, box="40")])
    agent_file(led, "implementer-task-5.md", "expect 5 min\n", 35)
    assert report(led)[0].endswith("alive 35")
    write_ledger(led, [dispatch(120, A, box="10")])
    agent_file(led, "implementer-task-5.md", "expect 5 min\n", 14)
    assert report(led)[0].endswith("alive 14")


def test_transcript_keeps_agent_alive(led, tmp_path):
    write_ledger(led, [dispatch(60, A)])
    agent_file(led, "implementer-task-5.md", "work\n", 40)
    sub = tmp_path / "roots" / "proj" / "sess" / "subagents"
    sub.mkdir(parents=True)
    t = sub / f"agent-{A}.jsonl"
    t.write_text("{}", encoding="utf-8")
    os.utime(t, (ts(3), ts(3)))
    assert report(led) == [f"{A} implementer task 5 alive 3"]


def test_task_output_file_keeps_agent_alive(led, tmp_path):
    write_ledger(led, [dispatch(60, A)])
    out = tmp_path / "roots" / "t" / "s" / "tasks"
    out.mkdir(parents=True)
    f = out / f"{A}.output"
    f.write_text("x", encoding="utf-8")
    os.utime(f, (ts(2), ts(2)))
    assert report(led) == [f"{A} implementer task 5 alive 2"]


def test_other_agents_transcript_is_ignored(led, tmp_path):
    write_ledger(led, [dispatch(60, A)])
    sub = tmp_path / "roots" / "proj" / "sess" / "subagents"
    sub.mkdir(parents=True)
    t = sub / f"agent-{B}.jsonl"
    t.write_text("{}", encoding="utf-8")
    os.utime(t, (ts(1), ts(1)))
    assert report(led)[0].endswith("dead 60")


def test_no_files_counts_from_dispatch_time(led):
    write_ledger(led, [dispatch(5, A)])
    assert report(led) == [f"{A} implementer task 5 alive 5"]
    write_ledger(led, [dispatch(25, A)])
    assert report(led) == [f"{A} implementer task 5 dead 25"]


def test_resumed_agent_with_old_task_completed_is_not_finished(led):
    write_ledger(led, [
        dispatch(120, A),
        f"{iso(2)} | dispatch | task 5 | fix round 1 to implementer {A} (resumed), time box 25 min",
    ])
    agent_file(led, "implementer-task-5.md", "work\nTask Completed\n", 90)
    out = report(led)
    assert out == [f"{A} implementer task 5 alive 2"]


def test_resumed_agent_that_completes_again_is_finished(led):
    write_ledger(led, [
        dispatch(120, A),
        f"{iso(40)} | dispatch | task 5 | fix round 1 to implementer {A} (resumed), time box 25 min",
    ])
    agent_file(led, "implementer-task-5.md", "work\nTask Completed\nfix\nTask Completed\n", 10)
    assert report(led) == [f"{A} implementer task 5 finished 10"]


def test_later_dispatch_replaces_earlier_and_uses_new_time_box(led):
    write_ledger(led, [
        dispatch(200, A, box="15"),
        f"{iso(100)} | dispatch | task 5 | fix round 1 to implementer {A} (resumed), time box 90 min",
    ])
    agent_file(led, "implementer-task-5.md", "work\n", 80)
    assert report(led) == [f"{A} implementer task 5 alive 80"]


def test_done_for_scope_closes_dispatch(led):
    write_ledger(led, [dispatch(60, A), f"{iso(10)} | done | task 5 | proofs=1 review=clean",
                       dispatch(30, B, scope="task 6")])
    agent_file(led, "implementer-task-6.md", "w\n", 1)
    out = report(led)
    assert out == [f"{B} implementer task 6 alive 1"]


def test_replace_closes_that_agent_only(led):
    write_ledger(led, [dispatch(60, A), dispatch(59, B, role="reviewer"),
                       f"{iso(10)} | replace | task 5 | implementer {A} replaced by x"])
    agent_file(led, "reviewer-task-5.md", "w\n", 1)
    assert report(led) == [f"{B} reviewer task 5 alive 1"]


def test_dispatch_after_done_stays_open(led):
    write_ledger(led, [f"{iso(60)} | done | task 5 | x", dispatch(10, A)])
    assert len(report(led)) == 1


def test_role_parse_and_agent_fallback(led):
    write_ledger(led, [
        dispatch(10, A, role="researcher"),
        f"{iso(10)} | dispatch | task 6 | fresh helper {B} haiku",
        f"{iso(10)} | dispatch | task 7 | recovery {C} sonnet",
        f"{iso(10)} | dispatch | task 8 | no id here",
    ])
    out = report(led)
    assert out == [f"{A} researcher task 5 alive 10", f"{B} agent task 6 alive 10",
                   f"{C} recovery task 7 alive 10"]


def test_scope_id_matching_is_exact(led):
    write_ledger(led, [dispatch(10, A, scope="task 3")])
    agent_file(led, "implementer-task-3b.md", "Task Completed\n", 1)
    agent_file(led, "implementer-task-33.md", "Task Completed\n", 1)
    agent_file(led, "reviewer-task-3.md", "Task Completed\n", 1)
    assert report(led) == [f"{A} implementer task 3 alive 10"]


def test_phase_review_file_matches(led):
    write_ledger(led, [dispatch(30, A, scope="phase Phase 1: Foundation", role="reviewer")])
    agent_file(led, "reviewer-phase-1.md", "w\nTask Completed\n", 3)
    assert report(led) == [f"{A} reviewer phase Phase 1: Foundation finished 3"]


def test_crlf_ledger_and_agent_file(led):
    (led / "ledger.md").write_bytes(("# Ledger: p\r\n" + dispatch(30, A) + "\r\n").encode())
    f = led / "implementer-task-5.md"
    f.write_bytes(b"work\r\nTask Completed\r\n")
    os.utime(f, (ts(4), ts(4)))
    assert report(led) == [f"{A} implementer task 5 finished 4"]


def test_empty_when_no_ledger(led):
    assert report(led) == []


def test_cli_prints_lines_for_plan(tmp_repo):
    plan = tmp_repo / "docs" / "p.md"
    plan.parent.mkdir()
    plan.write_text("# P\n\nStatus: x\nLedger: docs/findings/p/ledger.md (in the repo)\n",
                    encoding="utf-8", newline="\n")
    d = tmp_repo / "docs" / "findings" / "p"
    d.mkdir(parents=True)
    now = datetime.now(timezone.utc)
    (d / "ledger.md").write_text(
        "# Ledger: p\n" + f"{now.isoformat(timespec='seconds')} | dispatch | task 1 | "
        f"implementer {A} sonnet, time box 15 min\n", encoding="utf-8", newline="\n")
    env = dict(os.environ, SIDEKICK_TRANSCRIPT_ROOTS=str(tmp_repo / "none"))
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "liveness.py"), str(plan)],
                       capture_output=True, text=True, env=env, cwd=str(tmp_repo))
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == f"{A} implementer task 1 alive 0"


def test_cli_bad_plan_exits_nonzero(tmp_path):
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "liveness.py"),
                        str(tmp_path / "missing.md")], capture_output=True, text=True)
    assert r.returncode != 0


# ---- phase 2 fix round ----

def clock(minutes_ago):
    return (NOW - timedelta(minutes=minutes_ago)).astimezone().strftime("%H:%M")


def test_expect_note_extends_only_from_its_own_timestamp(led):
    # the note is 100 min old; a later edit (30 min ago) must not stretch it
    write_ledger(led, [dispatch(200, A)])
    agent_file(led, "implementer-task-5.md", f"{iso(100)} expect 40 min\nmore work\n", 30)
    assert report(led)[0].endswith("dead 30")


def test_fresh_timestamped_expect_note_keeps_agent_alive(led):
    write_ledger(led, [dispatch(200, A)])
    agent_file(led, "implementer-task-5.md", f"{iso(30)} | expect 40 min\n", 29)
    assert report(led)[0].endswith("alive 29")


def test_expect_note_with_clock_time_uses_that_time(led):
    write_ledger(led, [dispatch(200, A)])
    agent_file(led, "implementer-task-5.md", f"{clock(90)} expect 40 min\nwork\n", 50)
    assert report(led)[0].endswith("dead 50")
    agent_file(led, "implementer-task-5.md", f"{clock(30)} expect 40 min\nwork\n", 20)
    assert report(led)[0].endswith("alive 20")


def test_expect_note_without_time_counts_from_file_mtime(led):
    write_ledger(led, [dispatch(200, A)])
    agent_file(led, "implementer-task-5.md", "expect 40 min\n", 50)
    assert report(led)[0].endswith("alive 50")


@pytest.mark.parametrize("last", ["**Task Completed**", "Task Completed.", "**Task Completed.**",
                                  "  Task Completed  ",
                                  "2026-12-04T16:05:06 Task Completed",
                                  "2026-12-04T16:05:06-06:00 | Task Completed",
                                  "2026-12-04 16:05 - Task Completed.",
                                  "16:05 Task Completed", "16:05:06 | Task Completed",
                                  "16:05 - **Task Completed**", "**16:05 Task Completed**"])
def test_task_completed_variants_finish(led, last):
    write_ledger(led, [dispatch(60, A)])
    agent_file(led, "implementer-task-5.md", f"work\n{last}\n\n", 7)
    assert report(led) == [f"{A} implementer task 5 finished 7"]


def test_task_completed_mid_text_does_not_finish(led):
    write_ledger(led, [dispatch(60, A)])
    agent_file(led, "implementer-task-5.md", "work\nTask Completed soon\n", 7)
    assert report(led)[0].split()[4] == "alive"


def test_uppercase_hex_agent_id(led):
    up = "ABCDEF0123456789A"
    write_ledger(led, [dispatch(10, up)])
    assert report(led) == [f"{up} implementer task 5 alive 10"]


def test_bad_utf8_in_ledger_and_agent_file(led):
    (led / "ledger.md").write_bytes(
        b"# Ledger: p\n" + dispatch(30, A).encode() + b"\n" + iso(5).encode() + b" | note | x | caf\xe9\n")
    f = led / "implementer-task-5.md"
    f.write_bytes(b"w\xff\nTask Completed\n")
    os.utime(f, (ts(4), ts(4)))
    assert report(led) == [f"{A} implementer task 5 finished 4"]


def test_replace_closes_only_the_first_id_in_its_details(led):
    write_ledger(led, [dispatch(60, A), dispatch(59, B, role="reviewer"),
                       f"{iso(10)} | replace | task 5 | {A} replaced by {B}"])
    agent_file(led, "reviewer-task-5.md", "w\n", 1)
    assert report(led) == [f"{B} reviewer task 5 alive 1"]


def test_replace_then_new_dispatch_keeps_new_agent(led):
    write_ledger(led, [dispatch(60, A), f"{iso(20)} | replace | task 5 | {A} replaced by {B}",
                       dispatch(19, B)])
    agent_file(led, "implementer-task-5.md", "w\n", 1)
    assert report(led) == [f"{B} implementer task 5 alive 1"]


def test_plan_scope_matches_final_reviewer_file(led):
    write_ledger(led, [dispatch(30, A, scope="plan", role="reviewer")])
    agent_file(led, "final-reviewer-plan.md", "w\nTask Completed\n", 3)
    assert report(led) == [f"{A} reviewer plan finished 3"]


def test_plan_scope_does_not_match_task_or_phase_files(led):
    write_ledger(led, [dispatch(30, A, scope="plan", role="reviewer")])
    agent_file(led, "reviewer-task-1.md", "Task Completed\n", 1)
    agent_file(led, "reviewer-phase-1.md", "Task Completed\n", 1)
    assert report(led) == [f"{A} reviewer plan dead 30"]
