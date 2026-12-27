# Small plan
Status: running
Spec: docs/spec.md
Ledger: docs/findings/small/ledger.md
Rules card: docs/findings/small/rules-card.md
Mode: subagents, current branch
Check command: python -m pytest -q
Global constraints: see below.

## Phase 1: Base

### Task 1: First thing

Goal: do the first thing.
Files: a.py
- [ ] Write the test
- [ ] Implement
Proof:
- What must be true: the first thing works.
- How: test output.
- Test: `python -m pytest tests/test_a.py -q`
- Artifact: proofs/task-1/pytest.txt
Done when: tests pass.

### Task 2: Second thing

Goal: do the second thing.
- [x] Write the test
- [ ] Implement
Risk: high
Proof:
- What must be true: the second thing is safe
  and stays safe.
- How: log line.
- Test: `python -m pytest tests/test_b.py -q`
- Artifact: proofs/task-2/a.txt, proofs/task-2/b.png,
  proofs/task-2/c.txt
Done when: tests pass.

## Phase 2: Extra

### Task 2b: Late addition

Goal: a task with no test.
- [ ] Look at the screen
- [ ] Checkpoint
Proof:
- What must be true: the screen looks right.
- How: Operator proof: open the page and look.
- Artifact: proofs/task-2b/screen.png
Done when: operator agrees.
