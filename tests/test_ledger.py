from oplib import ledger


def test_append_creates_with_header_and_lf(tmp_path):
    d = tmp_path / "led ger"
    d.mkdir()
    ledger.append(d, "dispatch", "task 3b", "implementer x", plan="docs/p.md")
    raw = (d / "ledger.md").read_bytes()
    assert raw.startswith(b"# Ledger: docs/p.md\n")
    assert b"\r" not in raw
    ev = ledger.events(d)
    assert len(ev) == 1
    assert (ev[0].event, ev[0].scope, ev[0].details) == ("dispatch", "task 3b", "implementer x")
    assert "T" in ev[0].time


def test_append_adds_missing_final_newline(tmp_path):
    (tmp_path / "ledger.md").write_bytes(b"# Ledger: p\n2026-01-01T00:00:00-06:00 | done | plan | x")
    ledger.append(tmp_path, "warning", "plan", "y")
    ev = ledger.events(tmp_path)
    assert [e.event for e in ev] == ["done", "warning"]


def test_events_accepts_any_event_and_crlf_and_pipes_in_details(tmp_path):
    (tmp_path / "ledger.md").write_bytes(
        b"# Ledger: p\r\n"
        b"2026-01-01T00:00:00-06:00 | ruling | task 3 | a | b\r\n"
        b"\r\n"
        b"garbage line\r\n"
        b"2026-01-01T00:00:01-06:00 | review-clean | phase Phase 1: X | ok\r\n")
    ev = ledger.events(tmp_path)
    assert [e.event for e in ev] == ["ruling", "review-clean"]
    assert ev[0].details == "a | b"
    assert ev[1].scope == "phase Phase 1: X"


def test_events_missing_ledger(tmp_path):
    assert ledger.events(tmp_path) == []


def test_known_events_constant():
    assert "dispatch" in ledger.EVENTS and "awaiting-operator" in ledger.EVENTS
    assert len(ledger.EVENTS) == 9


def test_observed_later_wins_and_filters_by_task(tmp_path):
    (tmp_path / "implementer-task-5.md").write_text(
        "Observed: proofs/task-5/pytest.txt -- 3 failed\n"
        "other line\n"
        "Observed: proofs/task-5/check.txt -- ok\n", newline="\n")
    (tmp_path / "reviewer-task-5.md").write_text(
        "Observed: proofs/task-5/pytest.txt -- 12 passed\r\n", newline="")
    (tmp_path / "implementer-task-3b.md").write_text(
        "Observed: proofs/task-3b/x.png -- seen\n", newline="\n")
    (tmp_path / "implementer-task-50.md").write_text(
        "Observed: proofs/task-50/z.txt -- no\n", newline="\n")
    got = ledger.observed(tmp_path, "5")
    assert got == {"proofs/task-5/pytest.txt": "12 passed", "proofs/task-5/check.txt": "ok"}
    assert ledger.observed(tmp_path, "3b") == {"proofs/task-3b/x.png": "seen"}
    assert ledger.observed(tmp_path, "7") == {}


def test_append_keeps_crlf_of_existing_file(tmp_path):
    f = tmp_path / "ledger.md"
    f.write_bytes(b"# Ledger: p\r\nline one\r\n")
    ledger.append(tmp_path, "warning", "plan", "y")
    data = f.read_bytes()
    assert data.count(b"\n") == data.count(b"\r\n") == 3


def test_append_crlf_file_without_final_newline(tmp_path):
    f = tmp_path / "ledger.md"
    f.write_bytes(b"# Ledger: p\r\nline one")
    ledger.append(tmp_path, "warning", "plan", "y")
    data = f.read_bytes()
    assert data.count(b"\n") == data.count(b"\r\n") == 3


def test_append_lf_file_stays_lf(tmp_path):
    f = tmp_path / "ledger.md"
    f.write_bytes(b"# Ledger: p\n")
    ledger.append(tmp_path, "warning", "plan", "y")
    assert b"\r" not in f.read_bytes()


def test_events_reads_bad_utf8_with_replacement(tmp_path):
    (tmp_path / "ledger.md").write_bytes(
        b"# Ledger: p\n2026-01-01T00:00:00-06:00 | done | task 1 | caf\xe9 ok\n")
    ev = ledger.events(tmp_path, errors="replace")
    assert [e.event for e in ev] == ["done"] and ev[0].details.startswith("caf")


def test_observed_reads_bad_utf8_with_replacement(tmp_path):
    (tmp_path / "implementer-task-5.md").write_bytes(
        b"junk \xff\xfe line\nObserved: proofs/a.txt -- ok \xe9\n")
    assert list(ledger.observed(tmp_path, "5", errors="replace")) == ["proofs/a.txt"]


# ---- phase 2 fix 3 ----

import pytest


@pytest.mark.parametrize("prefix", [
    "2026-12-04T15:43 | ", "2026-12-04T15:43:10 ", "2026-12-04T15:43:10-06:00 | ",
    "2026-12-04 15:43 - ", "15:43 ", "15:43:10 | ", "15:43 - ", "9:05 | ",
])
def test_observed_accepts_leading_timestamp(tmp_path, prefix):
    (tmp_path / "implementer-task-8.md").write_text(
        f"{prefix}Observed: proofs/task-8/pytest.txt -- 42 passed\n", newline="\n")
    assert ledger.observed(tmp_path, "8") == {"proofs/task-8/pytest.txt": "42 passed"}


@pytest.mark.parametrize("prefix", ["- ", "note: ", "* ", "15:43 note ", "x15:43 ", "> "])
def test_observed_rejects_other_prefix(tmp_path, prefix):
    (tmp_path / "implementer-task-8.md").write_text(
        f"{prefix}Observed: proofs/task-8/pytest.txt -- 42 passed\n", newline="\n")
    assert ledger.observed(tmp_path, "8") == {}


def test_observed_timestamped_crlf_and_later_wins(tmp_path):
    (tmp_path / "implementer-task-8.md").write_bytes(
        b"15:40 | Observed: a.txt -- old\r\n15:41 | Observed: a.txt -- new\r\n")
    assert ledger.observed(tmp_path, "8") == {"a.txt": "new"}
