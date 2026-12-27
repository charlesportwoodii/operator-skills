# Review and the Fix Round

Part of running-plans. Use it when a task or a phase reaches its end checkpoint, and again for each fix round.

## What gets reviewed

- **One phase reviewer per phase** (Sonnet, `sidekick:reviewer`). A phase is a `## Phase` heading in the plan. A plan with no phases is one phase: its reviewer is dispatched with scope `plan` (`dispatch | plan | ...`, file `reviewer-plan.md`), and its clean result is `review-clean | plan`. The reviewer starts when the phase's last task has its end checkpoint. It reads the phase's start-to-end checkpoint diff, the briefs, the reports, and every proof.
- **A task reviewer** for each task marked `Risk: high` (shared APIs, data safety, security), as well.
- **One whole-plan review** (Opus) at the end. See [hand-over.md](hand-over.md).

Template: [../templates/reviewer.md](../templates/reviewer.md). The same template serves a task and a phase. Send the text inside its code fence (the line above it gives the agent type and description), with every placeholder replaced. Ledger file: `docs/findings/<plan-slug>/reviewer-task-N.md` or `reviewer-phase-P.md`.

## The review package

The lead writes the diff to a file. It does not read the diff itself.

`python "${CLAUDE_PLUGIN_ROOT}/scripts/checkpoint.py" diff <start id> <end id> --brief-files "<file,file,...>" --out <file>`

The brief files are comma-separated, with no spaces inside the list. For a phase, FROM is the start checkpoint of the phase's first task and TO is the end checkpoint of its last task. Files that changed and that no brief names are listed in the package under "changed outside this task". They may be another session's or the operator's edits. They are not the task's work.

## Reviewer inputs

The brief file, the implementer's ledger file (its report is at the end), the diff file, the start and end checkpoint ids, the proof block, the proof paths, and the global constraints that bind the task. Copy the constraints verbatim from the plan or the spec: exact values, formats, and stated relationships between components.

Rules for the prompt:

- No open-ended directives ("check all uses") without a concrete, task-specific reason.
- Do not ask a reviewer to re-run tests the implementer already ran on the same code.
- Never pre-judge: do not tell a reviewer to ignore or not flag an issue. If the prompt you are writing contains "do not flag", "at most Minor", or "the plan chose", stop. Let the reviewer raise it and rule later.
- Tell the reviewer to run every command in the foreground and to leave nothing running after its report.
- A shared API change: add "every other repo in the plan that uses it still builds".

A reviewer never edits product files or proofs. It opens every image proof. A proof file that exists but shows the wrong thing fails.

## After the report

Write `review | task N | <verdict and counts>` (or `phase P`). Read the report in the reviewer's ledger file.

- Minor findings go to the ledger as `ruling | task N | minor (deferred): <one line>`. They never enter the fix round. The whole-plan review reads that list.
- A finding the review labels plan-mandated, or one that conflicts with the plan's text, is the lead's to rule on. Weigh it against the plan, with the spec as the authority, and write the ruling before you act.
- A "cannot verify from diff" item is the lead's to settle. Check it yourself. If it is a real gap, it joins the findings.
- If the review is clean, write `review-clean | task N`, `review-clean | phase <Phase heading text>`, or `review-clean | plan` (no phases). Use the heading text exactly as in the plan, without the `## `. Then run `task_done.py`.

## The fix round

The round triggers on a failed spec check, any Critical or Important finding, or a gap you confirmed.

1. Make one list of the open findings. Rule on each item that is contrived (an input an agent would not meet in ordinary use) and park those now with a `ruling` line.
2. Save `checkpoint.py save "task N fix start"` and write `checkpoint | task N | fix start <id>`. Then resume the implementer with the findings verbatim and write the `dispatch ... (resumed)` line. Name the covering test files. A one-line fix does not need the whole suite.
3. The implementer fixes, runs the covering tests, appends a fix report to its ledger file (what changed, the tests, the command, the output), saves a checkpoint, and replies.
4. Confirm the fix report holds the covering tests, the command, and the output. Write the diff from the previous review's end checkpoint to the new one. Resume the reviewer with [../templates/re-review.md](../templates/re-review.md). It checks each finding as ADDRESSED or NOT ADDRESSED and flags new breakage in the fix diff only.
5. Write `review | task N | re-review 1: <result>`.

There is one fix round and one scoped re-review. After that, open findings are parked: `review-parked | task N | <finding> -- ruling: <why the code stands, or that it is real and deferred>`. A finding that is real and that a later task builds on gets a ruling that says what the later task must do, and the ruling is carried into that task's dispatch.

Park only at the cap. Parking earlier to end the loop is pre-judging.

## The narrow fix

Allowed only when a re-review finds something an agent could hit in ordinary use. In subagents mode the lead never makes it. The resumed implementer (or a fresh one given the finding) does. Then the lead:

1. Runs the task's Test line itself and reads the output.
2. Writes a `ruling` line: the finding, the change, the test.
3. Does not dispatch another review.

In inline mode the lead is the implementer and makes the fix, then does steps 1 and 2.

A finding that needs a contrived input to trigger is parked with a ruling, not fixed. A task that is still stuck after the one fix round is parked with a ruling, or brought to the operator. Never run a second full round to chase new findings. New findings on code the fix did not touch go to the ledger as deferred.

## Checks the lead runs itself

- Every "tests pass" claim, before it is recorded: run the task's Test line, send output to a file, read the file. The full check command runs only at the end of a phase and of the plan.
- Every claim that a proof was opened: the lead opens each image proof itself before `task_done.py`.
