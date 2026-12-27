---
name: requesting-code-review
description: Use when completing tasks or implementing major features, to verify work meets requirements before reporting done
---

# Requesting Code Review

Dispatch a code reviewer subagent to catch issues before they cascade. The reviewer gets precisely crafted context for evaluation — never your session's history.

**Core principle:** Review early, review often.

## When to Request Review

**Mandatory:**
- After each task in sidekick:running-plans
- After completing major feature
- Before reporting done

**Optional but valuable:**
- When stuck (fresh perspective)
- Before refactoring (baseline check)
- After fixing complex bug

## How to Request

**1. Save checkpoints and write the diff:**
```bash
python "${CLAUDE_PLUGIN_ROOT}/scripts/checkpoint.py" save "task N start"   # before the work; prints FROM
python "${CLAUDE_PLUGIN_ROOT}/scripts/checkpoint.py" save "task N end"     # after the work; prints TO
python "${CLAUDE_PLUGIN_ROOT}/scripts/checkpoint.py" diff <FROM> <TO> --out <diff-file>
```
Add `--brief-files A,B` to `diff` when the brief names the files to show in full.

**2. Dispatch code reviewer subagent:**

Dispatch a `sidekick:reviewer` subagent, filling the template at [code-reviewer.md](code-reviewer.md). The prompt carries the lines `Rules card: <path>`, `Ledger file: <path>` and `Plugin folder: <path>` first; the hooks check the first two while a plan is active. The reviewer ends its ledger with `Task Completed`.

**Placeholders:**
- `<DESCRIPTION>` - Brief summary of what you built
- `<PLAN_OR_REQUIREMENTS>` - What it should do
- `<FROM>` - Checkpoint id before the work
- `<TO>` - Checkpoint id after the work
- `<DIFF_FILE>` - Path of the checkpoint diff file

**3. Act on feedback:**
- Fix Critical issues immediately
- Fix Important issues before proceeding
- Note Minor issues for later
- Push back if reviewer is wrong (with reasoning)

## Example

```
[Just completed Task 2: Add verification function]

You: Let me request code review before proceeding.

python scripts/checkpoint.py save "task 2 end"
python scripts/checkpoint.py diff e93c624d2bff 4b1f07a9c3d8 --out docs/findings/deployment/task-2.diff

[Dispatch code reviewer subagent]
  DESCRIPTION: Added verifyIndex() and repairIndex() with 4 issue types
  PLAN_OR_REQUIREMENTS: Task 2 from docs/superpowers/plans/deployment-plan.md
  FROM: e93c624d2bff
  TO: 4b1f07a9c3d8
  DIFF_FILE: docs/findings/deployment/task-2.diff

[Subagent returns]:
  Strengths: Clean architecture, real tests
  Issues:
    Important: Missing progress indicators
    Minor: Magic number (100) for reporting interval
  Assessment: Ready to proceed

You: [Fix progress indicators]
[Continue to Task 3]
```

## Common Rationalizations

| Excuse | Reality |
|--------|---------|
| "I'll just review the diff myself instead of dispatching a reviewer" | You're the coordinator — reviewing the diff inline burns the context window you need to keep driving the work. Dispatch a reviewer subagent: the diff and the evaluation live in its context, and only the findings come back to you. |
| "The reviewer needs my whole session history to understand the change" | Hand it precisely crafted context, never your session's history. That keeps the reviewer on the work product, not your thought process. |

## Red Flags

**Never:**
- Skip review because "it's simple"
- Ignore Critical issues
- Proceed with unfixed Important issues
- Argue with valid technical feedback

**If reviewer wrong:**
- Push back with technical reasoning
- Show code/tests that prove it works
- Request clarification

See template at: [code-reviewer.md](code-reviewer.md)
