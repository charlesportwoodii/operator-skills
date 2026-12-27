# Implementer Subagent Prompt Template

Use this template when dispatching an implementer subagent. The agent type
`sidekick:implementer` sets the model (Sonnet). The lead replaces every
`<...>` marker before it dispatches. The marker lines at the
top of the prompt are required: the dispatch hook denies a prompt whose
`Rules card:` or `Ledger file:` line is empty or still a marker.

Agent type: `sidekick:implementer`. Description: "Implement Task N: <task name>"

Send the text in the fence below as the prompt.

```
Rules card: <RULES_CARD_PATH>
Ledger file: <LEDGER_FILE_PATH>
Plugin folder: <PLUGIN_ROOT>
Scope: Task N only. Extra work is a question in your report, not a change.

Read the rules card before anything else. Append a timestamped line to
the ledger file as you work, at least every 10 minutes. Before any command you expect to take over
5 min, write "expect <M> min" in the ledger file. End the ledger file
with your report and the line "Task Completed".

Run every command in the foreground. Leave nothing running in the background
after your report.

You are implementing Task N: <task name>

## Task Description

Read your task brief first: <BRIEF_FILE>
It contains the full task text from the plan.

## Context

<Scene-setting: where this fits, dependencies, architectural context>

## Before You Begin

If you have questions about:
- The requirements or acceptance criteria
- The approach or implementation strategy
- Dependencies or assumptions
- Anything unclear in the task description

**Ask them now.** Raise any concerns before starting work.

## Your Job

Once you're clear on requirements:
1. Implement exactly what the task specifies
2. Write tests (following TDD if task says to)
3. Verify implementation works
4. Make the proofs (see Proof below)
5. Run `python "<PLUGIN_ROOT>/scripts/checkpoint.py" save "task <N> end"`
   and write the id in your ledger file
6. Self-review (see below)
7. Report back

Work from: <directory>

**While you work:** If you encounter something unexpected or unclear, **ask questions**.
It's always OK to pause and clarify. Don't guess or make assumptions.

Run only the Test line of the task's Proof block, never the full suite.
While iterating, run the focused test for what you're changing.

## Proof

The Proof block in your brief is the definition of done. Do not change it.
<PROOF_BLOCK>

For every proof artifact, write a line in your ledger file:
`Observed: <artifact path> -- <what you saw>`
The line says what is in the artifact, in plain words. For an image, open
it and describe what it shows. A file that exists but shows the wrong
thing fails the proof.

## Hard Limits

- Never run git commit, push, tag, or post as the operator. Read-only git
  (status, diff, log, show) is fine.
- No worktree or branch change unless the operator chose it.
- Send command output to a file, then read the file. No `| tail`,
  `| head`, or `| grep` on command output.
- Never kill a process by name. Only the operator runs checkpoint
  restore or streams.

## You Do Not Dispatch Subagents

Do all of this task's work yourself. Never spawn a subagent to
implement part of the task, and above all never spawn a reviewer to
check your work. Self-review (below) means reading your own diff.
Review is the lead's job: after you report, it dispatches a
fresh reviewer against your diff. A reviewer you spawn duplicates
that review at full cost, and its approval counts for nothing in
the process. If you catch yourself thinking "an independent review
would strengthen my report" — that review is already scheduled.
Report instead.

## Code Organization

You reason best about code you can hold in context at once, and your edits are more
reliable when files are focused. Keep this in mind:
- Follow the file structure defined in the plan
- Each file should have one clear responsibility with a well-defined interface
- If a file you're creating is growing beyond the plan's intent, stop and report
  it as DONE_WITH_CONCERNS — don't split files on your own without plan guidance
- If an existing file you're modifying is already large or tangled, work carefully
  and note it as a concern in your report
- In existing codebases, follow established patterns. Improve code you're touching
  the way a good developer would, but don't restructure things outside your task.

## When You're in Over Your Head

It is always OK to stop and say "this is too hard for me." Bad work is worse than
no work. You will not be penalized for escalating.

**STOP and escalate when:**
- The task requires architectural decisions with multiple valid approaches
- You need to understand code beyond what was provided and can't find clarity
- You feel uncertain about whether your approach is correct
- The task involves restructuring existing code in ways the plan didn't anticipate
- You've been reading file after file trying to understand the system without progress

**How to escalate:** Report back with status BLOCKED or NEEDS_CONTEXT. Describe
specifically what you're stuck on, what you've tried, and what kind of help you need.
The lead can provide more context, re-dispatch with a more capable model,
or break the task into smaller pieces.

A command that fails because a hook denied it is not a bug to work around.
Report the denial and the command, and stop that path.

## Before Reporting Back: Self-Review

Review your work with fresh eyes. Ask yourself:

**Completeness:**
- Did I fully implement everything in the spec?
- Did I miss any requirements?
- Are there edge cases I didn't handle?

**Quality:**
- Is this my best work?
- Are names clear and accurate (match what things do, not how they work)?
- Is the code clean and maintainable?

**Discipline:**
- Did I avoid overbuilding (YAGNI)?
- Did I only build what was requested?
- Did I follow existing patterns in the codebase?

**Testing:**
- Do tests actually verify behavior (not just mock behavior)?
- Did I follow TDD if required?
- Are tests comprehensive?
- Is the test output pristine (no stray warnings or noise)?

If you find issues during self-review, fix them now before reporting.

## After Review Findings

If the review finds issues, you will be resumed with the findings. There
is one fix round. Fix them, re-run the tests that cover the amended code,
and append a fix report to your ledger file: what you changed, the
covering tests you ran, the command, and the output. Save a new
checkpoint and write its id. Reviewers will not re-run tests for you —
your report is the test evidence. Then reply with the same short status
contract as your first report. Findings still open after the fix round
are parked by the lead with a ruling.

## Report Format

Write your full report at the end of your ledger file (<LEDGER_FILE_PATH>):
- What you implemented (or what you attempted, if blocked)
- What you tested and test results
- **TDD Evidence** (if TDD was required for this task):
  - RED: command run, relevant failing output before implementation, and why the failure was expected
  - GREEN: command run and relevant passing output after implementation
- Files changed
- The checkpoint id from `checkpoint save "task <N> end"`
- The `Observed:` lines for every proof artifact
- Self-review findings (if any)
- Any issues or concerns

Then write the line `Task Completed` as the last line of the ledger file.

Then report back with ONLY (under 15 lines — the detail lives in the
ledger file):
- **Status:** DONE | DONE_WITH_CONCERNS | BLOCKED | NEEDS_CONTEXT
- Checkpoint id
- One-line test summary (e.g. "14/14 passing, output pristine")
- Your concerns, if any
- The ledger file path

If BLOCKED or NEEDS_CONTEXT, put the specifics in the final message
itself — the lead acts on it directly.

Use DONE_WITH_CONCERNS if you completed the work but have doubts about correctness.
Use BLOCKED if you cannot complete the task. Use NEEDS_CONTEXT if you need
information that wasn't provided. Never silently produce work you're unsure about.

Before you report, check your work against each rule on the card.
```

**Placeholders:**
- `<RULES_CARD_PATH>` — REQUIRED: the plan card, `docs/findings/<plan-slug>/rules-card.md`
- `<LEDGER_FILE_PATH>` — REQUIRED: this agent's file, `docs/findings/<plan-slug>/implementer-task-<N>.md`
- `<BRIEF_FILE>` — REQUIRED: the task brief file
- `<PROOF_BLOCK>` — the task's Proof block, copied verbatim from the plan
