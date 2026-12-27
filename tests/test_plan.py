from pathlib import Path

import pytest

from oplib import plan

FIX = Path(__file__).resolve().parent / "fixtures"


def test_both_fixtures_parse_the_same():
    a = plan.load(FIX / "plan_lf.md")
    b = plan.load(FIX / "plan_crlf.md")
    assert a == b
    assert a.header["Status"] == "running"
    assert a.header["Rules card"] == "docs/findings/small/rules-card.md"
    assert a.header["Check command"] == "python -m pytest -q"
    assert [t.n for t in a.tasks] == ["1", "2", "2b"]
    assert a.phases == {"Phase 1: Base": ["1", "2"], "Phase 2: Extra": ["2b"]}


def test_phase_title_and_risk():
    p = plan.load(FIX / "plan_lf.md")
    t = {t.n: t for t in p.tasks}
    assert t["2b"].phase == "Phase 2: Extra"
    assert t["2b"].title == "Late addition"
    assert t["2"].risk_high is True
    assert t["1"].risk_high is False


def test_boxes_and_proof():
    t = {t.n: t for t in plan.load(FIX / "plan_lf.md").tasks}
    assert [c for _, c in t["1"].boxes] == [False, False]
    assert [c for _, c in t["2"].boxes] == [True, False]
    lines = (FIX / "plan_lf.md").read_text(encoding="utf-8").splitlines()
    for ln, _ in t["1"].boxes:
        assert lines[ln - 1].startswith("- [")
    pr = t["2"].proof
    assert pr.must_be_true == "the second thing is safe and stays safe."
    assert pr.how == "log line."
    assert pr.test == "python -m pytest tests/test_b.py -q"
    assert pr.artifacts == ["proofs/task-2/a.txt", "proofs/task-2/b.png", "proofs/task-2/c.txt"]
    assert pr.operator is False


def test_test_absent_and_operator():
    t = {t.n: t for t in plan.load(FIX / "plan_lf.md").tasks}
    assert t["2b"].proof.test is None
    assert t["2b"].proof.operator is True
    assert t["1"].proof.operator is False


def test_no_phase_heading(tmp_path):
    p = tmp_path / "p.md"
    p.write_text("# X\nStatus: running\n\n### Task 1: A\n- [ ] one\n", newline="\n")
    loaded = plan.load(p)
    assert loaded.tasks[0].phase == ""
    assert loaded.phases == {"": ["1"]}
    assert loaded.tasks[0].proof.test is None


def test_tick_task_crlf_changes_only_that_task():
    src = (FIX / "plan_crlf.md").read_bytes()
    assert b"\r\n" in src
    import shutil, tempfile
    with tempfile.TemporaryDirectory() as d:
        dst = Path(d) / "my plan.md"
        shutil.copyfile(FIX / "plan_crlf.md", dst)
        plan.tick_task(dst, "2")
        out = dst.read_bytes()
    a, b = src.split(b"\r\n"), out.split(b"\r\n")
    assert len(a) == len(b)
    diff = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
    assert len(diff) == 1  # task 2 has one unticked box
    assert a[diff[0]] == b"- [ ] Implement" and b[diff[0]] == b"- [x] Implement"
    assert out.count(b"\r\n") == src.count(b"\r\n")
    assert out.count(b"\n") == out.count(b"\r\n")


def test_tick_task_lf_and_no_final_newline(tmp_path):
    src = (FIX / "plan_lf.md").read_bytes().rstrip(b"\n")
    p = tmp_path / "p.md"
    p.write_bytes(src)
    plan.tick_task(p, "2b")
    out = p.read_bytes()
    assert not out.endswith(b"\n")
    assert out.replace(b"[x]", b"[ ]") == src.replace(b"[x]", b"[ ]")
    t = {t.n: t for t in plan.load(p).tasks}
    assert all(c for _, c in t["2b"].boxes)
    assert [c for _, c in t["1"].boxes] == [False, False]


def test_tick_does_not_touch_other_text(tmp_path):
    p = tmp_path / "p.md"
    p.write_bytes(b"### Task 1: A\n- [ ] a\nnote - [ ] not a box\n### Task 2: B\n- [ ] b\n")
    plan.tick_task(p, "1")
    assert p.read_bytes() == b"### Task 1: A\n- [x] a\nnote - [ ] not a box\n### Task 2: B\n- [ ] b\n"


def test_tick_unknown_task(tmp_path):
    p = tmp_path / "p.md"
    p.write_bytes(b"### Task 1: A\n- [ ] a\n")
    with pytest.raises(KeyError):
        plan.tick_task(p, "9")


def test_set_status_first_line_only_keeps_crlf(tmp_path):
    p = tmp_path / "p.md"
    shutil_src = (FIX / "plan_crlf.md").read_bytes()
    p.write_bytes(shutil_src + b"Status: other\r\n")
    plan.set_status(p, "done")
    out = p.read_bytes()
    assert out.startswith(b"# Small plan\r\nStatus: done\r\n")
    assert out.endswith(b"Status: other\r\n")
    assert plan.load(p).header["Status"] == "done"


def test_real_plan_loads():
    real = Path(__file__).resolve().parent.parent / "docs/superpowers/plans/2026-12-02-operator-skills.md"
    if not real.exists():
        pytest.skip("plan not present")
    p = plan.load(real)
    assert "3b" in [t.n for t in p.tasks]
    assert p.header["Status"]


# ---- phase 2 fix round ----

def parse(text: str, bom: bool = False):
    data = text.encode("utf-8")
    return plan.parse((b"\xef\xbb\xbf" + data) if bom else data)


@pytest.mark.parametrize("line", ["Risk: high", "risk: HIGH", "Risk: High (touches the hook)",
                                  "  RISK:  high - careful", "Risk: high."])
def test_risk_line_variants(line):
    t = parse(f"### Task 1: A\n{line}\n- [ ] x\n").tasks[0]
    assert t.risk_high is True


@pytest.mark.parametrize("line", ["Risk: low", "Risk: highly unlikely", "No risk: high here",
                                  "Risk:"])
def test_risk_line_negatives(line):
    assert parse(f"### Task 1: A\n{line}\n").tasks[0].risk_high is False


def test_fenced_code_is_ignored():
    text = ("Status: running\n\n### Task 1: A\n- [ ] real\n```\n### Task 9: fake\n- [ ] boxed\n"
            "Risk: high\n## Phase 7: no\nProof:\n```\n~~~\n- [x] tilde\n~~~\n- [ ] after\n")
    p = parse(text)
    assert [t.n for t in p.tasks] == ["1"]
    assert p.tasks[0].risk_high is False
    assert [c for _, c in p.tasks[0].boxes] == [False, False]
    assert p.phases == {"": ["1"]}


def test_fenced_status_line_in_header_is_ignored():
    p = parse("# T\n```\nStatus: fake\n```\nStatus: real\n\n### Task 1: A\n")
    assert p.header["Status"] == "real"


def test_blank_line_inside_proof_is_tolerated():
    text = ("### Task 1: A\nProof:\n- What must be true: it works\n\n- How: log line\n\n"
            "- Test: `python -m pytest -q`\n- Artifact: a.txt, b.txt\n\nDone when: x\n")
    pr = parse(text).tasks[0].proof
    assert (pr.must_be_true, pr.how, pr.test) == ("it works", "log line", "python -m pytest -q")
    assert pr.artifacts == ["a.txt", "b.txt"]


def test_blank_line_then_other_text_ends_proof():
    text = "### Task 1: A\nProof:\n- How: log\n\n- Test: not part\n"
    # a list item that is a proof key still counts; plain prose after a blank does not
    text2 = "### Task 1: A\nProof:\n- How: log\n\nSome prose.\n- Test: later\n"
    assert parse(text).tasks[0].proof.test == "not part"
    assert parse(text2).tasks[0].proof.test is None


@pytest.mark.parametrize("heading,n,title", [
    ("### Task 3.1: Sub step", "3.1", "Sub step"),
    ("### Task 3 - Dash title", "3", "Dash title"),
    ("### Task 3 : Space colon", "3", "Space colon"),
    ("### Task 3b - Late", "3b", "Late"),
    ("### Task 4: Plain", "4", "Plain"),
])
def test_task_heading_variants(heading, n, title):
    t = parse(f"{heading}\n- [ ] x\n").tasks[0]
    assert (t.n, t.title) == (n, title)


def test_tick_task_with_dotted_id(tmp_path):
    p = tmp_path / "p.md"
    p.write_bytes(b"### Task 3.1 - A\n- [ ] a\n### Task 3.2 - B\n- [ ] b\n")
    plan.tick_task(p, "3.1")
    assert p.read_bytes() == b"### Task 3.1 - A\n- [x] a\n### Task 3.2 - B\n- [ ] b\n"


def test_tick_skips_fenced_boxes(tmp_path):
    p = tmp_path / "p.md"
    p.write_bytes(b"### Task 1: A\n- [ ] a\n```\n- [ ] in fence\n```\n")
    plan.tick_task(p, "1")
    assert p.read_bytes() == b"### Task 1: A\n- [x] a\n```\n- [ ] in fence\n```\n"


def test_utf8_bom_plan_parses_and_keeps_bytes(tmp_path):
    text = "Status: running\nLedger: docs/findings/p/ledger.md\n\n## Phase 1: A\n### Task 1: A\n- [ ] x\n"
    p = parse(text, bom=True)
    assert p.header["Status"] == "running" and p.header["Ledger"].startswith("docs/")
    assert [t.n for t in p.tasks] == ["1"]
    f = tmp_path / "p.md"
    f.write_bytes(b"\xef\xbb\xbf" + text.encode())
    plan.tick_task(f, "1")
    plan.set_status(f, "done")
    out = f.read_bytes()
    assert out.startswith(b"\xef\xbb\xbfStatus: done\n") and b"- [x] x" in out


def test_set_status_only_in_header(tmp_path):
    p = tmp_path / "p.md"
    p.write_bytes(b"# T\n\n### Task 1: A\nStatus: in body\n")
    with pytest.raises(KeyError):
        plan.set_status(p, "done")
    assert p.read_bytes() == b"# T\n\n### Task 1: A\nStatus: in body\n"
    p.write_bytes(b"# T\nStatus: x\n## Phase 1: P\nStatus: later\n")
    plan.set_status(p, "done")
    assert p.read_bytes() == b"# T\nStatus: done\n## Phase 1: P\nStatus: later\n"


def test_set_status_skips_fenced_status(tmp_path):
    p = tmp_path / "p.md"
    p.write_bytes(b"# T\n```\nStatus: fake\n```\nStatus: x\n\n### Task 1: A\n")
    plan.set_status(p, "done")
    assert p.read_bytes() == b"# T\n```\nStatus: fake\n```\nStatus: done\n\n### Task 1: A\n"


@pytest.mark.parametrize("bad", ["a\nb", "a\r\nb", "done\n", "x\ry"])
def test_set_status_rejects_newlines(tmp_path, bad):
    p = tmp_path / "p.md"
    p.write_bytes(b"Status: x\n")
    with pytest.raises(ValueError):
        plan.set_status(p, bad)
    assert p.read_bytes() == b"Status: x\n"


def test_tick_task_writes_atomically(tmp_path, monkeypatch):
    p = tmp_path / "p.md"
    p.write_bytes(b"### Task 1: A\n- [ ] a\n")
    calls = []
    real = plan.os.replace
    monkeypatch.setattr(plan.os, "replace", lambda a, b: (calls.append((a, b)), real(a, b))[1])
    plan.tick_task(p, "1")
    assert len(calls) == 1 and calls[0][1] == p and calls[0][0] != p
    assert not list(tmp_path.glob("*.tmp"))
    # a failed replace leaves the old file whole and no temp file
    p.write_bytes(b"### Task 1: A\n- [ ] a\n")

    def boom(a, b):
        raise OSError("replace failed")

    monkeypatch.setattr(plan.os, "replace", boom)
    with pytest.raises(OSError):
        plan.tick_task(p, "1")
    assert p.read_bytes() == b"### Task 1: A\n- [ ] a\n"
    assert not list(tmp_path.glob("*.tmp"))
