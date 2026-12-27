"""task_start and task_done (spec 7.7)."""
import json
import subprocess
import sys
from pathlib import Path

from conftest import ROOT, git

DONE = ROOT / "scripts" / "task_done.py"
START = ROOT / "scripts" / "task_start.py"
LEDGER_REL = "docs/findings/p"

PLAN = """# Plan

Status: {status}
Ledger: docs/findings/p/ledger.md (in the new repo)

## Phase 1: Foundation

### Task 1: One
- [ ] step a
- [ ] step b
Proof:
- What must be true: a
- How: {how}
- Test: {test}
- Artifact: {artifacts}
{risk}

### Task 2: Two
- [ ] step c
Proof:
- What must be true: b
- How: test output
- Artifact: proofs/task-2/two.txt
Done when: ok
"""


def make(repo: Path, crlf=False, how="test output", test="python -c \"print(1)\"",
         artifacts="proofs/task-1/out.txt", risk="Risk: high",
         status="not started") -> Path:
    test = test if not test.strip(" `") else f"`{test}`"
    text = PLAN.format(how=how, test=test, artifacts=artifacts, risk=risk, status=status)
    if crlf:
        text = text.replace("\n", "\r\n")
    p = repo / LEDGER_REL / "plan.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(text.encode("utf-8"))
    return p


def ldir(repo: Path) -> Path:
    return repo / LEDGER_REL


def artifact(repo: Path, n="1", name="out.txt", observe=True, data=b"x"):
    f = ldir(repo) / "proofs" / f"task-{n}" / name
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(data)
    if observe:
        with open(ldir(repo) / f"implementer-task-{n}.md", "ab") as fh:
            fh.write(f"Observed: proofs/task-{n}/{name} -- saw it\n".encode())


def event(repo: Path, ev: str, scope: str):
    from oplib import ledger
    ledger.append(ldir(repo), ev, scope, "")


def run(script, plan, n, cwd):
    return subprocess.run([sys.executable, str(script), str(plan), n], cwd=cwd,
                          capture_output=True, text=True)


def snap(repo):
    return ((ldir(repo) / "plan.md").read_bytes(),
            (ldir(repo) / "ledger.md").read_bytes() if (ldir(repo) / "ledger.md").exists() else b"")


def ready(repo):
    """Task 1 with review and a proof artifact in place."""
    p = make(repo)
    artifact(repo)
    event(repo, "review-clean", "task 1")
    return p


def refuse(script_plan_n, repo, step, text):
    plan, n = script_plan_n
    before = snap(repo)
    r = run(DONE, plan, n, repo)
    assert r.returncode == 1, r.stdout + r.stderr
    assert f"task-done: step {step} failed:" in r.stderr
    assert text in r.stderr
    assert r.stdout == ""
    assert snap(repo) == before


def test_no_review(tmp_repo, state_root):
    p = make(tmp_repo)
    artifact(tmp_repo)
    refuse((p, "1"), tmp_repo, 1, "review")


def test_phase_review_ok_for_plain_task_not_for_risk_high(tmp_repo, state_root):
    p = make(tmp_repo, risk="")
    artifact(tmp_repo)
    event(tmp_repo, "review-parked", "phase Phase 1: Foundation")
    r = run(DONE, p, "1", tmp_repo)
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "task 1 closed"
    assert "review=parked" in (ldir(tmp_repo) / "ledger.md").read_text()
    # Risk: high needs a task review
    p = make(tmp_repo, risk="Risk: high")
    refuse((p, "1"), tmp_repo, 1, "review")


def test_missing_artifact(tmp_repo, state_root):
    p = make(tmp_repo)
    event(tmp_repo, "review-clean", "task 1")
    refuse((p, "1"), tmp_repo, 2, "artifact missing")


def test_missing_observed(tmp_repo, state_root):
    p = make(tmp_repo)
    artifact(tmp_repo, observe=False)
    event(tmp_repo, "review-clean", "task 1")
    refuse((p, "1"), tmp_repo, 2, "Observed")


def test_bare_artifact_name(tmp_repo, state_root):
    p = make(tmp_repo, artifacts="out.txt")
    artifact(tmp_repo)
    event(tmp_repo, "review-clean", "task 1")
    assert run(DONE, p, "1", tmp_repo).returncode == 0


def _image_setup(repo, state_root, marker=True, read=False):
    p = make(repo, artifacts="proofs/task-1/shot.PNG")
    artifact(repo, name="shot.PNG")
    event(repo, "review-clean", "task 1")
    img = ldir(repo) / "proofs" / "task-1" / "shot.PNG"
    if marker:
        (state_root / "active").mkdir(parents=True)
        # different case and slash style on purpose
        (state_root / "active" / "s1.json").write_text(json.dumps(
            {"plan": str(p).upper().replace("\\", "/"), "ledger_dir": str(ldir(repo)),
             "repo": str(repo)}))
    if read:
        (state_root / "imagereads").mkdir(parents=True)
        (state_root / "imagereads" / "s1.log").write_text(str(img).lower() + "\n")
    return p


def test_image_not_opened(tmp_repo, state_root):
    p = _image_setup(tmp_repo, state_root)
    refuse((p, "1"), tmp_repo, 2, "image not opened")


def test_image_no_active_session(tmp_repo, state_root):
    p = _image_setup(tmp_repo, state_root, marker=False)
    refuse((p, "1"), tmp_repo, 2, "no active plan session; run plan_active start")


def test_image_opened_passes(tmp_repo, state_root):
    p = _image_setup(tmp_repo, state_root, read=True)
    r = run(DONE, p, "1", tmp_repo)
    assert r.returncode == 0, r.stderr


def test_awaiting_operator(tmp_repo, state_root):
    p = make(tmp_repo, how="operator proof: look")
    artifact(tmp_repo)
    event(tmp_repo, "review-clean", "task 1")
    event(tmp_repo, "awaiting-operator", "task 1")
    refuse((p, "1"), tmp_repo, 2, "awaiting operator")


def test_operator_answered_passes_step_2(tmp_repo, state_root):
    p = make(tmp_repo, how="operator proof: look")
    artifact(tmp_repo)
    event(tmp_repo, "review-clean", "task 1")
    event(tmp_repo, "awaiting-operator", "task 1")
    event(tmp_repo, "operator-answer", "task 1")
    r = run(DONE, p, "1", tmp_repo)
    assert r.returncode == 0, r.stderr


def test_operator_new_wait_after_answer_fails(tmp_repo, state_root):
    p = make(tmp_repo, how="operator proof: look")
    artifact(tmp_repo)
    event(tmp_repo, "review-clean", "task 1")
    event(tmp_repo, "awaiting-operator", "task 1")
    event(tmp_repo, "operator-answer", "task 1")
    event(tmp_repo, "awaiting-operator", "task 1")
    refuse((p, "1"), tmp_repo, 2, "awaiting operator")


def test_failing_test(tmp_repo, state_root):
    p = make(tmp_repo, test="python -c \"import sys; print('boom'); sys.exit(3)\"")
    artifact(tmp_repo)
    event(tmp_repo, "review-clean", "task 1")
    refuse((p, "1"), tmp_repo, 3, "test exited 3")
    assert "boom" in (ldir(tmp_repo) / "proofs" / "task-1" / "test.txt").read_text()


def test_happy_path_and_last_task_sets_done(tmp_repo, state_root):
    p = ready(tmp_repo)
    s = run(START, p, "1", tmp_repo)
    assert s.returncode == 0, s.stderr
    start_id = s.stdout.strip()
    r = run(DONE, p, "1", tmp_repo)
    assert r.returncode == 0, r.stderr
    assert r.stdout == "task 1 closed\n"
    plan = p.read_text()
    assert "- [x] step a" in plan and "- [x] step b" in plan and "- [ ] step c" in plan
    assert "Status: running" in plan
    last = (ldir(tmp_repo) / "ledger.md").read_text().strip().split("\n")[-1].split(" | ")
    assert last[1:3] == ["done", "task 1"]
    assert f"start={start_id}" in last[3] and "proofs=1" in last[3] and "review=clean" in last[3]
    done_id = last[3].split("done=")[1].split()[0]
    assert len(done_id) == 12
    assert (ldir(tmp_repo) / "proofs/task-1/test.txt").read_text().splitlines() == ['$ python -c "print(1)"', "1"]
    # task 2 last
    artifact(tmp_repo, n="2", name="two.txt")
    event(tmp_repo, "review-clean", "phase Phase 1: Foundation")
    r = run(DONE, p, "2", tmp_repo)
    assert r.returncode == 0, r.stderr
    assert "Status: done" in p.read_text()
    meta = list((state_root / "checkpoints").glob("*/meta.json"))
    assert meta and "done_at" in json.loads(meta[0].read_text())


def test_start_behaviour(tmp_repo, state_root):
    p = make(tmp_repo)
    r = run(START, p, "9", tmp_repo)
    assert r.returncode == 1
    s = run(START, p, "1", tmp_repo)
    assert s.returncode == 0 and len(s.stdout.strip()) == 12
    assert "Status: running" in p.read_text()
    line = (ldir(tmp_repo) / "ledger.md").read_text().strip().split("\n")[-1]
    assert line.endswith(f"| checkpoint | task 1 | start {s.stdout.strip()}")
    p.write_text(p.read_text().replace("- [ ] step a", "- [x] step a")
                 .replace("- [ ] step b", "- [x] step b"), newline="\n")
    again = run(START, p, "1", tmp_repo)
    assert again.returncode == 1 and "already ticked" in again.stderr


def test_crlf_only_task_boxes_change(tmp_repo, state_root):
    p = make(tmp_repo, crlf=True)
    artifact(tmp_repo)
    event(tmp_repo, "review-clean", "task 1")
    before = p.read_bytes()
    r = run(DONE, p, "1", tmp_repo)
    assert r.returncode == 0, r.stderr
    after = p.read_bytes()
    expect = before.replace(b"- [ ] step a", b"- [x] step a").replace(b"- [ ] step b", b"- [x] step b")
    assert after == expect
    assert b"\r\n" in after and after.count(b"\n") == after.count(b"\r\n")


def test_run_from_subfolder_with_space_path(tmp_repo, state_root):
    assert " " in str(tmp_repo)
    p = ready(tmp_repo)
    sub = tmp_repo / "docs"
    r = run(DONE, p, "1", sub)
    assert r.returncode == 0, r.stderr
    assert git(tmp_repo, "status", "--porcelain") is not None


# ---------------------------------------------------------------- fix round 1
import os
import stat

import pytest

sys.path.insert(0, str(ROOT / "scripts"))
CP = ROOT / "scripts" / "checkpoint.py"


def cplist(repo):
    r = subprocess.run([sys.executable, str(CP), "list", "--repo", str(repo)],
                       capture_output=True, text=True)
    return r.stdout


def setup_art(repo, artifacts, observe_all=True):
    p = make(repo, artifacts=artifacts)
    for a in artifacts.split(","):
        a = a.strip()
        n = "1"
        artifact(repo, n=n, name=Path(a).name, observe=observe_all)
    event(repo, "review-clean", "task 1")
    return p


# item 1: artifact containment
def _outside(repo, art, make_file):
    p = make(repo, artifacts=art)
    make_file()
    with open(ldir(repo) / "implementer-task-1.md", "ab") as fh:
        fh.write(f"Observed: {art} -- saw\n".encode())
    event(repo, "review-clean", "task 1")
    refuse((p, "1"), repo, 2, "artifact outside proofs/task-1")


def test_artifact_dotdot_outside(tmp_repo, state_root):
    _outside(tmp_repo, "../outside.txt", lambda: (ldir(tmp_repo) / "outside.txt").write_text("x"))


def test_artifact_absolute_outside(tmp_repo, state_root):
    a = (tmp_repo / "a.txt").as_posix()
    _outside(tmp_repo, a, lambda: None)


def test_artifact_dotdot_inside_path(tmp_repo, state_root):
    _outside(tmp_repo, "proofs/task-1/../../plan.md", lambda: None)


def test_artifact_other_task_folder(tmp_repo, state_root):
    def mk():
        f = ldir(tmp_repo) / "proofs/task-2/two.txt"
        f.parent.mkdir(parents=True)
        f.write_text("x")
    _outside(tmp_repo, "proofs/task-2/two.txt", mk)


# item 2: all-or-nothing
def test_ledger_unwritable_leaves_plan_unchanged(tmp_repo, state_root):
    p = ready(tmp_repo)
    event(tmp_repo, "warning", "plan")
    led = ldir(tmp_repo) / "ledger.md"
    before = snap(tmp_repo)
    os.chmod(led, stat.S_IREAD)
    try:
        r = run(DONE, p, "1", tmp_repo)
    finally:
        os.chmod(led, stat.S_IWRITE | stat.S_IREAD)
    assert r.returncode == 1
    assert "task-done: step 6 failed:" in r.stderr
    assert snap(tmp_repo) == before


def test_plan_unwritable_names_step_5_and_changes_nothing(tmp_repo, state_root):
    p = ready(tmp_repo)
    before = snap(tmp_repo)
    os.chmod(p, stat.S_IREAD)
    try:
        r = run(DONE, p, "1", tmp_repo)
    finally:
        os.chmod(p, stat.S_IWRITE | stat.S_IREAD)
    assert r.returncode == 1
    assert "task-done: step 5 failed:" in r.stderr
    assert snap(tmp_repo) == before


def _last_task_ready(repo):
    p = ready(repo)
    assert run(DONE, p, "1", repo).returncode == 0
    artifact(repo, n="2", name="two.txt")
    event(repo, "review-clean", "phase Phase 1: Foundation")
    return p


def test_mark_done_failure_restores_plan(tmp_repo, state_root, monkeypatch):
    import task_done
    p = _last_task_ready(tmp_repo)
    before = snap(tmp_repo)
    real = task_done.checkpoint

    def fake(repo, *args):
        if args[0] == "mark-done":
            raise RuntimeError("no store")
        return real(repo, *args)
    monkeypatch.setattr(task_done, "checkpoint", fake)
    with pytest.raises(task_done.Refused) as ei:
        task_done.run(str(p), "2")
    assert ei.value.step == 5
    assert snap(tmp_repo) == before


def test_ledger_append_error_restores_plan_in_process(tmp_repo, state_root, monkeypatch):
    import task_done
    p = ready(tmp_repo)
    before = snap(tmp_repo)

    def boom(*a, **k):
        raise OSError("disk")
    monkeypatch.setattr(task_done.ledger, "append", boom)
    with pytest.raises(task_done.Refused) as ei:
        task_done.run(str(p), "1")
    assert ei.value.step == 6
    assert snap(tmp_repo) == before


def test_plan_write_is_atomic_temp_then_replace(tmp_repo, monkeypatch):
    from oplib import plan as planlib
    p = make(tmp_repo)
    seen = []
    real = os.replace
    monkeypatch.setattr(os, "replace", lambda a, b: (seen.append((a, b)), real(a, b))[1])
    planlib.tick_task(p, "1")
    planlib.set_status(p, "running")
    assert len(seen) == 2
    for a, b in seen:
        assert Path(a).parent == Path(b).parent and Path(a) != Path(b)


# item 3: blank Test, no proof
@pytest.mark.parametrize("test", ["", "   ", "``"])
def test_blank_test_line(tmp_repo, state_root, test):
    p = make(tmp_repo, test=test)
    artifact(tmp_repo)
    event(tmp_repo, "review-clean", "task 1")
    refuse((p, "1"), tmp_repo, 3, "Test line is empty")


def test_no_test_no_artifact(tmp_repo, state_root):
    p = make(tmp_repo, artifacts="x")
    t = p.read_text().replace("- Test: `python -c \"print(1)\"`\n", "").replace("- Artifact: x\n", "")
    p.write_text(t, newline="\n")
    event(tmp_repo, "review-clean", "task 1")
    refuse((p, "1"), tmp_repo, 2, "no proof: the Proof block names no Test and no Artifact")


# item 4: empty Observed
def test_observed_empty_text(tmp_repo, state_root):
    p = make(tmp_repo)
    artifact(tmp_repo, observe=False)
    (ldir(tmp_repo) / "implementer-task-1.md").write_bytes(b"Observed: proofs/task-1/out.txt -- \n")
    event(tmp_repo, "review-clean", "task 1")
    refuse((p, "1"), tmp_repo, 2, "Observed line for proofs/task-1/out.txt is empty")


# item 5: unprompted answer closes
def test_operator_answer_without_awaiting_closes(tmp_repo, state_root):
    p = make(tmp_repo, how="operator proof: look")
    artifact(tmp_repo)
    event(tmp_repo, "review-clean", "task 1")
    event(tmp_repo, "operator-answer", "task 1")
    assert run(DONE, p, "1", tmp_repo).returncode == 0


# item 6 is in test_ledger.py

# item 7: double start
def test_double_start_and_restart(tmp_repo, state_root):
    p = make(tmp_repo)
    first = run(START, p, "1", tmp_repo).stdout.strip()
    r = run(START, p, "1", tmp_repo)
    assert r.returncode == 1
    assert f"task 1 already started ({first}); pass --restart to start again" in r.stderr
    n_lines = (ldir(tmp_repo) / "ledger.md").read_text().count("\n")
    r = run(START, p, "1", tmp_repo)  # still refused, nothing logged
    assert (ldir(tmp_repo) / "ledger.md").read_text().count("\n") == n_lines
    r = subprocess.run([sys.executable, str(START), str(p), "1", "--restart"], cwd=tmp_repo,
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert f"start {r.stdout.strip()}" in (ldir(tmp_repo) / "ledger.md").read_text()


def test_start_allowed_after_done_event_for_other_task(tmp_repo, state_root):
    p = make(tmp_repo)
    event(tmp_repo, "checkpoint", "task 2")  # other scope does not count
    assert run(START, p, "1", tmp_repo).returncode == 0


# item 8: invalid UTF-8
def test_invalid_utf8_plan(tmp_repo, state_root):
    p = ready(tmp_repo)
    p.write_bytes(p.read_bytes() + b"\xff\xfe\n")
    before = snap(tmp_repo)
    r = run(DONE, p, "1", tmp_repo)
    assert r.returncode == 1 and "task-done: step 0 failed: cannot read" in r.stderr
    assert "Traceback" not in r.stderr
    assert snap(tmp_repo) == before


def test_invalid_utf8_ledger(tmp_repo, state_root):
    p = ready(tmp_repo)
    with open(ldir(tmp_repo) / "ledger.md", "ab") as fh:
        fh.write(b"\xff\xfe\n")
    before = snap(tmp_repo)
    r = run(DONE, p, "1", tmp_repo)
    assert r.returncode == 1 and "task-done: step 0 failed: cannot read" in r.stderr
    assert "Traceback" not in r.stderr
    assert snap(tmp_repo) == before


# item 9: " (" cut
def test_ledger_header_cut_at_paren(tmp_repo, state_root):
    p = ready(tmp_repo)  # header has "(in the new repo)"
    assert run(DONE, p, "1", tmp_repo).returncode == 0
    assert (ldir(tmp_repo) / "ledger.md").read_text().count("| done |") == 1


# item 10: already closed
def test_already_closed(tmp_repo, state_root):
    p = ready(tmp_repo)
    assert run(DONE, p, "1", tmp_repo).returncode == 0
    before = snap(tmp_repo)
    r = run(DONE, p, "1", tmp_repo)
    assert r.returncode == 1
    assert "task-done: step 0 failed: task 1 already closed" in r.stderr
    assert snap(tmp_repo) == before


# item 11: mutation survivors
def test_review_scope_exact_not_prefix(tmp_repo, state_root):
    p = make(tmp_repo, risk="")
    artifact(tmp_repo)
    event(tmp_repo, "review-clean", "task 10")
    event(tmp_repo, "review-clean", "phase Phase 1: Foundation and more")
    refuse((p, "1"), tmp_repo, 1, "review")


@pytest.mark.parametrize("seq,word", [(("review-clean", "review-parked"), "parked"),
                                      (("review-parked", "review-clean"), "clean")])
def test_latest_review_event_wins(tmp_repo, state_root, seq, word):
    p = make(tmp_repo)
    artifact(tmp_repo)
    for e in seq:
        event(tmp_repo, e, "task 1")
    assert run(DONE, p, "1", tmp_repo).returncode == 0
    assert f"review={word}" in (ldir(tmp_repo) / "ledger.md").read_text()


def test_observed_needed_for_every_artifact(tmp_repo, state_root):
    p = make(tmp_repo, artifacts="proofs/task-1/out.txt, proofs/task-1/b.txt")
    artifact(tmp_repo)
    artifact(tmp_repo, name="b.txt", observe=False)
    event(tmp_repo, "review-clean", "task 1")
    refuse((p, "1"), tmp_repo, 2, "proofs/task-1/b.txt")


def test_observed_only_from_task_files(tmp_repo, state_root):
    p = make(tmp_repo)
    artifact(tmp_repo, observe=False)
    (ldir(tmp_repo) / "notes.md").write_bytes(b"Observed: proofs/task-1/out.txt -- saw\n")
    (ldir(tmp_repo) / "implementer-task-2.md").write_bytes(b"Observed: proofs/task-1/out.txt -- saw\n")
    event(tmp_repo, "review-clean", "task 1")
    refuse((p, "1"), tmp_repo, 2, "Observed")


def _op(repo, events):
    p = make(repo, how="operator proof: look")
    artifact(repo)
    event(repo, "review-clean", "task 1")
    for e, sc in events:
        event(repo, e, sc)
    return p


def test_operator_answer_for_other_task_does_not_count(tmp_repo, state_root):
    p = _op(tmp_repo, [("awaiting-operator", "task 1"), ("operator-answer", "task 2")])
    refuse((p, "1"), tmp_repo, 2, "awaiting operator")
    p = _op(tmp_repo, [("operator-answer", "task 10")])
    refuse((p, "1"), tmp_repo, 2, "awaiting operator")


def test_other_task_awaiting_does_not_block(tmp_repo, state_root):
    p = _op(tmp_repo, [("awaiting-operator", "task 1"), ("operator-answer", "task 1"),
                       ("awaiting-operator", "task 2")])
    assert run(DONE, p, "1", tmp_repo).returncode == 0


def test_image_marker_for_other_plan(tmp_repo, state_root):
    p = _image_setup(tmp_repo, state_root, marker=False)
    (state_root / "active").mkdir(parents=True)
    (state_root / "active" / "s9.json").write_text(json.dumps(
        {"plan": str(tmp_repo / "other.md"), "ledger_dir": "x", "repo": str(tmp_repo)}))
    (state_root / "imagereads").mkdir(parents=True)
    img = ldir(tmp_repo) / "proofs" / "task-1" / "shot.PNG"
    (state_root / "imagereads" / "s9.log").write_text(str(img) + "\n")
    refuse((p, "1"), tmp_repo, 2, "no active plan session")


def test_image_read_by_other_session_does_not_count(tmp_repo, state_root):
    p = _image_setup(tmp_repo, state_root)  # s1 owns the plan, read nothing
    (state_root / "active" / "s2.json").write_text(json.dumps(
        {"plan": str(tmp_repo / "other.md"), "ledger_dir": "x", "repo": str(tmp_repo)}))
    (state_root / "imagereads").mkdir(parents=True)
    img = ldir(tmp_repo) / "proofs" / "task-1" / "shot.PNG"
    (state_root / "imagereads" / "s2.log").write_text(str(img) + "\n")
    refuse((p, "1"), tmp_repo, 2, "image not opened")


def test_image_log_path_case_and_slashes(tmp_repo, state_root):
    p = _image_setup(tmp_repo, state_root)
    (state_root / "imagereads").mkdir(parents=True)
    img = ldir(tmp_repo) / "proofs" / "task-1" / "shot.PNG"
    (state_root / "imagereads" / "s1.log").write_text(str(img).upper().replace("\\", "/") + "\n")
    assert run(DONE, p, "1", tmp_repo).returncode == 0


def test_test_runs_in_repo_and_captures_stderr(tmp_repo, state_root):
    cmd = ("python -c \"import os,sys; print(os.getcwd()); "
           "print('on-stderr', file=sys.stderr)\"")
    p = make(tmp_repo, test=cmd)
    artifact(tmp_repo)
    event(tmp_repo, "review-clean", "task 1")
    r = run(DONE, p, "1", tmp_repo / "docs")
    assert r.returncode == 0, r.stderr
    out = (ldir(tmp_repo) / "proofs/task-1/test.txt").read_text()
    want = os.path.normcase(str(tmp_repo.resolve()))
    assert want in [os.path.normcase(os.path.realpath(x)) for x in out.splitlines()]
    assert "on-stderr" in out


def test_done_checkpoint_saved_with_label(tmp_repo, state_root):
    p = ready(tmp_repo)
    assert run(DONE, p, "1", tmp_repo).returncode == 0
    listing = cplist(tmp_repo)
    assert "task 1 done" in listing
    line = (ldir(tmp_repo) / "ledger.md").read_text().strip().split("\n")[-1]
    done_id = line.split("done=")[1].split()[0]
    assert done_id in listing


MARK = "python -c \"open('marker.txt','w').write('x')\""


def test_order_review_before_proof_and_test(tmp_repo, state_root):
    p = make(tmp_repo, test=MARK)  # no review, no artifact
    refuse((p, "1"), tmp_repo, 1, "review")
    assert not (tmp_repo / "marker.txt").exists()


def test_order_proof_before_test(tmp_repo, state_root):
    p = make(tmp_repo, test=MARK)  # review ok, artifact missing
    event(tmp_repo, "review-clean", "task 1")
    refuse((p, "1"), tmp_repo, 2, "artifact missing")
    assert not (tmp_repo / "marker.txt").exists()


def test_failed_test_saves_no_checkpoint(tmp_repo, state_root):
    p = make(tmp_repo, test="python -c \"import sys; sys.exit(1)\"")
    artifact(tmp_repo)
    event(tmp_repo, "review-clean", "task 1")
    refuse((p, "1"), tmp_repo, 3, "test exited 1")
    assert "task 1 done" not in cplist(tmp_repo)


def test_start_keeps_status_unless_not_started(tmp_repo, state_root):
    p = make(tmp_repo, status="paused")
    assert run(START, p, "1", tmp_repo).returncode == 0
    assert "Status: paused" in p.read_text()


def test_start_checkpoint_saved_with_label_and_id(tmp_repo, state_root):
    p = make(tmp_repo)
    cid = run(START, p, "1", tmp_repo).stdout.strip()
    listing = cplist(tmp_repo)
    assert "task 1 start" in listing and cid in listing


# fix B
def test_restart_logged_and_done_uses_first_start(tmp_repo, state_root):
    p = ready(tmp_repo)
    first = run(START, p, "1", tmp_repo).stdout.strip()
    r = subprocess.run([sys.executable, str(START), str(p), "1", "--restart"], cwd=tmp_repo,
                       capture_output=True, text=True)
    second = r.stdout.strip()
    assert r.returncode == 0 and second != first
    text = (ldir(tmp_repo) / "ledger.md").read_text()
    assert f"| checkpoint | task 1 | restart {second}" in text
    assert f"| checkpoint | task 1 | start {second}" not in text
    assert run(DONE, p, "1", tmp_repo).returncode == 0
    last = text and (ldir(tmp_repo) / "ledger.md").read_text().strip().split("\n")[-1]
    assert f"start={first} " in last


def test_artifact_task_10_folder_refused_for_task_1(tmp_repo, state_root):
    def mk():
        f = ldir(tmp_repo) / "proofs/task-10/x"
        f.parent.mkdir(parents=True)
        f.write_text("x")
    _outside(tmp_repo, "proofs/task-10/x", mk)


def test_failed_test_adds_no_checkpoint_after_start(tmp_repo, state_root):
    p = make(tmp_repo, test="python -c \"import sys; sys.exit(1)\"")
    artifact(tmp_repo)
    event(tmp_repo, "review-clean", "task 1")
    cid = run(START, p, "1", tmp_repo).stdout.strip()
    before = cplist(tmp_repo)
    refuse((p, "1"), tmp_repo, 3, "test exited 1")
    after = cplist(tmp_repo)
    assert "task 1 done" not in after
    assert after == before and after.splitlines()[0].startswith(cid)


def test_closes_task_whose_observed_line_is_timestamped(tmp_repo, state_root):
    p = make(tmp_repo)
    artifact(tmp_repo, observe=False)
    with open(ldir(tmp_repo) / "implementer-task-1.md", "ab") as fh:
        fh.write(b"2026-12-04T15:43 | Observed: proofs/task-1/out.txt -- saw it\n")
    event(tmp_repo, "review-clean", "task 1")
    r = run(DONE, p, "1", tmp_repo)
    assert r.returncode == 0, r.stderr
    assert r.stdout == "task 1 closed\n"


NOPHASE = PLAN.replace("## Phase 1: Foundation\n\n", "")


def _nophase(repo, risk):
    p = ldir(repo) / "plan.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(NOPHASE.format(how="test output", test="`python -c \"print(1)\"`",
                                artifacts="proofs/task-1/out.txt", risk=risk, status="not started"),
                 encoding="utf-8", newline="\n")
    artifact(repo)
    return p


def test_plan_review_closes_task_when_plan_has_no_phases(tmp_repo, state_root):
    p = _nophase(tmp_repo, risk="")
    event(tmp_repo, "review-clean", "plan")
    r = run(DONE, p, "1", tmp_repo)
    assert r.returncode == 0, r.stderr
    assert "review=clean" in (ldir(tmp_repo) / "ledger.md").read_text()


def test_plan_parked_closes_task_when_plan_has_no_phases(tmp_repo, state_root):
    p = _nophase(tmp_repo, risk="")
    event(tmp_repo, "review-parked", "plan")
    r = run(DONE, p, "1", tmp_repo)
    assert r.returncode == 0, r.stderr
    assert "review=parked" in (ldir(tmp_repo) / "ledger.md").read_text()


def test_plan_review_not_enough_for_risk_high(tmp_repo, state_root):
    p = _nophase(tmp_repo, risk="Risk: high")
    event(tmp_repo, "review-clean", "plan")
    refuse((p, "1"), tmp_repo, 1, "review")


def test_plan_review_not_accepted_when_plan_has_phases(tmp_repo, state_root):
    p = make(tmp_repo, risk="")
    artifact(tmp_repo)
    event(tmp_repo, "review-clean", "plan")
    refuse((p, "1"), tmp_repo, 1, "review")


def _observed_as(repo, path_text, n="1", name="implementer-task-1.md"):
    artifact(repo, n=n, observe=False)
    with open(ldir(repo) / name, "ab") as fh:
        fh.write(f"Observed: {path_text} -- saw it\n".encode())
    event(repo, "review-clean", "task 1")


def _closes(repo, path_text):
    p = make(repo)
    _observed_as(repo, path_text)
    r = run(DONE, p, "1", repo)
    assert r.returncode == 0, r.stderr


def test_observed_repo_relative_path_closes(tmp_repo, state_root):
    _closes(tmp_repo, f"{LEDGER_REL}/proofs/task-1/out.txt")


def test_observed_absolute_path_closes(tmp_repo, state_root):
    _closes(tmp_repo, str(ldir(tmp_repo) / "proofs" / "task-1" / "out.txt"))


def test_observed_absolute_backslash_path_closes(tmp_repo, state_root):
    _closes(tmp_repo, str(ldir(tmp_repo) / "proofs" / "task-1" / "out.txt").replace("/", "\\"))


def test_observed_ledger_relative_path_closes(tmp_repo, state_root):
    _closes(tmp_repo, "proofs/task-1/out.txt")


def test_observed_bare_name_closes_for_path_artifact(tmp_repo, state_root):
    _closes(tmp_repo, "out.txt")


def test_observed_for_other_task_folder_does_not_count(tmp_repo, state_root):
    p = make(tmp_repo)
    artifact(tmp_repo, observe=False)
    artifact(tmp_repo, n="2", name="out.txt", observe=False)
    with open(ldir(tmp_repo) / "implementer-task-1.md", "ab") as fh:
        fh.write(b"Observed: proofs/task-2/out.txt -- saw it\n")
    event(tmp_repo, "review-clean", "task 1")
    refuse((p, "1"), tmp_repo, 2, "Observed")
