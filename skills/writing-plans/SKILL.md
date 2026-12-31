---
name: writing-plans
description: Use when you have a spec or requirements for a multi-step task, before touching code
---

# Writing Plans

## Overview

Write implementation plans for an engineer who has not seen this codebase or this spec. Assume they write idiomatic code in the project's language once they know the exact interface and the exact test, and that they will make a reasonable choice wherever the plan leaves one open. What they cannot know is what you decided: which files, which names and signatures, which values from the spec, which tests prove each task. Document those. Give them the whole plan as bite-sized tasks. DRY. YAGNI. TDD. Frequent checkpoints.

"The operator" means the human who owns the work. Identity actions (commit, push, tag, posts from the operator's account) are the operator's alone. A plan never has a step for them.

**Announce at start:** "I'm using the writing-plans skill to create the implementation plan."

**Save plans to:** `docs/superpowers/plans/YYYY-MM-DD-<feature-name>.md` in the repo the work is in. Never save a plan in a folder above the repos.
- (Operator preferences for plan location override this default)

## Scope Check

If the spec covers multiple independent subsystems, it should have been broken into sub-project specs during brainstorming. If it wasn't, suggest breaking this into separate plans — one per subsystem. Each plan should produce working, testable software on its own.

## Ask How and Where

Two choices, made by the operator, for any repo:

- **How:** `inline` (the lead does the tasks itself) or `subagents` (the lead hands tasks to agents).
- **Where:** `current branch` (the default) or `new worktree` (a stream).

If the operator already said it in the session, use that. If not, ask once, in plain words. Never pick a worktree on your own. Record the answer in the `Mode:` line of the plan header, for example `Mode: subagents, current branch`.

## File Structure

Before defining tasks, map out which files will be created or modified and what each one is responsible for. This is where decomposition decisions get locked in.

- Design units with clear boundaries and well-defined interfaces. Each file should have one clear responsibility.
- You reason best about code you can hold in context at once, and your edits are more reliable when files are focused. Prefer smaller, focused files over large ones that do too much.
- Files that change together should live together. Split by responsibility, not by technical layer.
- In existing codebases, follow established patterns. If the codebase uses large files, don't unilaterally restructure - but if a file you're modifying has grown unwieldy, including a split in the plan is reasonable.

This structure informs the task decomposition. Each task should produce self-contained changes that make sense independently.

## Task Right-Sizing

A task is the smallest unit that carries its own test cycle and is worth a
fresh reviewer's gate. When drawing task boundaries: fold setup,
configuration, scaffolding, and documentation steps into the task whose
deliverable needs them; split only where a reviewer could meaningfully
reject one task while approving its neighbor. Each task ends with an
independently testable deliverable.

## Step Granularity

**Each step is one action with a checkable result:**
- "Write the failing test" - step
- "Run it to make sure it fails" - step
- "Implement the minimal code to make the test pass" - step
- "Run the tests and make sure they pass" - step
- "Checkpoint: run the check command" - step

A plan has no step that commits, pushes, or tags. A checkpoint step runs the plan's Check command (and saves a checkpoint when the plan says so). The operator commits.

## Write the Plan Card

Every plan has a rules card at `docs/findings/<plan-slug>/rules-card.md`. Nobody writes rules by hand for each repo; derive the card from what exists:

- the general card shipped with the plugin (`rules/general-card.md`),
- the repo's `CLAUDE.md` and `AGENTS.md` (whatever they hold),
- the spec,
- what the operator said in the session: code style, run and test commands, limits, facts they corrected.

Rules for the card:
- Under 40 lines. One rule per line, in plain words.
- Include the check command and the smallest-test rule (never the full suite to check one test).
- End with a "Facts learned" part. It is empty at first. The lead adds a line there when the operator corrects a fact during the run.
- Do not invent rules the sources do not support.

## Plan Document Header

**Every plan MUST start with this header.** The header is the `Key: value` lines before the first `##` heading. Tools read these keys by name.

```markdown
# [Feature Name] plan

Status: not started
Spec: [path to the spec/design doc this plan implements]
Ledger: docs/findings/<plan-slug>/ledger.md
Rules card: docs/findings/<plan-slug>/rules-card.md
Mode: [inline | subagents], [current branch | new worktree: <stream name>]
Check command: [the repo's own quick check, for example `npm test`]
Global constraints: [exact values and limits from the spec, or "see below"]

**Goal:** [One sentence describing what this builds]

**Architecture:** [2-3 sentences about approach]

**Tech Stack:** [Key technologies/libraries]

## At a glance

[The part the operator reads to approve the plan. Write it last, with
sidekick:writing-folium-notes. In this order:
1. A callout with what the operator must decide or do: an open choice, or
   the number of operator proofs and what they are. None: no callout.
2. A picture, when the plan has four or more tasks: a diagram of the parts
   and what changes in each, or of the order of the phases. Reuse the
   mockup of the spec when the plan builds something to look at.
3. A table with one row for each phase, or for each task when there are no
   phases: | Phase | What works after it | Tasks | Proof |]

## Global constraints

[The spec's project-wide requirements — version floors, dependency limits,
naming and copy rules, platform requirements — one line each, with exact
values copied verbatim from the spec. Every task's requirements implicitly
include this section.]

## Review Focus

[The five input classes or failure modes the spec implies but no task's
tests exercise that are most likely to bite a person using this software
— one line each, naming the input or condition and the behavior a
reasonable person would expect, most likely first. The spec is a vision
document: it says what the software must do, not everything it will
meet, and its silence on an input is not permission for that input to
break the program. Write the list here, once, with the spec in front of
you. Then, for each line, add the test that pins it to the task that
owns the code, in that task's own step style.]

---
```

`Status` is one of: not started, running, done, superseded. A plan with phases puts each group of tasks under a `## Phase N: Name` heading. A plan with no phases is one phase.

## Task Structure

````markdown
### Task N: [Component Name]

Goal: [one line]
Files:
- Create: `exact/path/to/file.py`
- Modify: `exact/path/to/existing.py:123-145`
- Test: `tests/exact/path/to/test.py`

Interfaces:
- Consumes: [what this task uses from earlier tasks — exact signatures]
- Produces: [what later tasks rely on — exact function names, parameter
  and return types. A task's implementer sees only their own task; this
  block is how they learn the names and types neighboring tasks use.]

- [ ] Write the failing test `test_specific_behavior`: it asserts `function(input) == expected`.
- [ ] Run it, expect FAIL with "function not defined".
- [ ] Implement `function(input: InputType) -> ResultType` in `exact/path/to/file.py`.
      One line on the approach when the signature and the test leave a choice.
- [ ] Run it, expect PASS.
- [ ] Checkpoint: run the check command, expect pass.
Proof:
- What must be true: [the expected result, in one sentence]
- How: [the proof method, see "Choose the Proof"]
- Test: `pytest tests/path/test.py::test_name -q`
- Artifact: proofs/task-N/name.txt
Done when: [the conditions that close the task]
````

Rules for the task block:
- Task headings are `### Task <id>: <title>`. The id is a number, or a number with a suffix such as `3b` or `3.1`.
- Steps are boxes: `- [ ]`. Only boxes tick.
- `Risk: high` is optional, on its own line. Use it for shared APIs, data safety, and security. A `Risk: high` task gets its own reviewer.
- `Test:` is optional. Omit it when no test applies. It names the smallest test that proves the task, never the full suite. The full suite and any e2e run once, at the end of the plan.
- `Artifact:` is a comma list of paths. Each path is under `proofs/task-N/` (next to the plan's ledger), where N is the task id.
- Write the Proof lines exactly as `- What must be true:`, `- How:`, `- Test:`, `- Artifact:`. The tools match these words.
- Size guide: about 35 lines per task; full code only where the exact code is the decision. A plan over 1,000 lines is split into phases.

## Choose the Proof

The Proof block is the definition of done. Only the operator changes it during the run. Decide it at planning time, for every task, from the tools this session has.

1. List the tools the session has: test runner, MCP servers (screenshot or input tools), the Chrome extension, design tools, app and server logs.
2. Pick a method per task, in this order of preference:
   1. **Test command with expected output.** Name the smallest test.
   2. **Screenshot** from a tool Claude drives (an MCP screenshot or input tool, the Chrome extension, a design tool).
   3. **A log line** read from an app, server, or game log.
   4. **Operator proof:** no tool can show it. Write `How: operator proof, <exact steps>`. The lead batches these into one request and records the operator's answer as the proof. A task with an operator proof stays open until the operator answers.
3. For each image or log proof, `What must be true` states the expected result. The agent writes an `Observed: <artifact> -- <what it saw>` line for every artifact, and a reviewer compares the two. A file that exists but shows the wrong thing fails. The lead opens every image artifact.
4. Design work uses the reference-image loop: one reference image from the operator, one change per turn, and a screenshot compared with the reference after each change. Put the reference path and the loop in `How`.

Planning checks, for every task:
- If `How` says the proof is a test or test output, the task must have a `Test:` line (and an artifact for its output, such as `proofs/task-N/pytest.txt`).
- A Proof block with neither a `Test:` line nor an `Artifact:` is not allowed. The task-done script refuses it.
- A `Test:` line is never blank.
- Every artifact path is under `proofs/task-N/`.

## What a Step Contains

A step is done when the implementer can write exactly one reasonable thing
from it. That is the whole requirement: unambiguous, not complete. Each kind
of step carries what makes it unambiguous and nothing more:

- **A test step:** the test's name and its assertions, as code, with the
  spec's exact values in them.
- **A code step:** the exact signature (name, parameters, return type), the
  file it lives in, and the specific values the spec pins. The implementer
  writes the body. A body appears only for an algorithm the signature and
  tests do not determine, or for exact copy the spec fixes.
- **A verification step:** the command to run and the output that means it
  passed.
- **A reference to another task:** that task's Interfaces block says what
  to use; the plan does not repeat that task's code.

A plan is the set of decisions the implementer cannot make alone. A plan
longer than the code it describes has written the code instead. Lines that
decide nothing ("TBD", "handle edge cases", "add appropriate validation",
"write tests for the above", a type or function no task defines) are the
opposite failure, and the self-review catches both.

## Self-Review

After writing the complete plan, look at the spec with fresh eyes and check the plan against it. This is a checklist you run yourself — not a subagent dispatch.

**1. Spec coverage:** Skim each section/requirement in the spec. Can you point to a task that implements it? List any gaps.

**2. Step scan:** Every step must let the implementer write exactly one reasonable thing, and no step may carry more than that: a line that decides nothing is a gap, a function body the signature and tests already determine is a transcript. Fix both.

**3. Type consistency:** Do the types, method signatures, and property names you used in later tasks match what you defined in earlier tasks? A function called `clearLayers()` in Task 3 but `clearFullLayers()` in Task 7 is a bug.

**4. Review Focus:** For each input class or failure mode the spec implies, is there a task whose tests exercise it? The five uncovered ones most likely to bite a person go in the Review Focus section, and each line there gets its test added to the owning task. An empty section means you checked and found none, not that you skipped the check.

**5. Proportion:** Compare the plan's length to the spec's. A plan several times longer than the spec it implements is a transcript of the program, not a plan. If code blocks are most of the document, replace bodies with signatures, test names and assertions, and check that each step is still unambiguous.

**6. Proof:** Every task has a Proof block with the four planning checks from "Choose the Proof". No step commits, pushes, or tags.

**7. Parse check:** Load the finished plan with the plugin's own parser, so a parse problem shows before hand-off. Run this with the plan path last (replace the plan path; the plugin path is filled in for you):

```
python -c "import sys; sys.path.insert(0, r'${CLAUDE_PLUGIN_ROOT}/scripts'); from oplib import plan; p = plan.load(sys.argv[1]); print('missing header keys:', [k for k in plan.HEADER_KEYS if k not in p.header]); [print('task', t.n, '| boxes', len(t.boxes), '| test', bool(t.proof.test), '| artifacts', len(t.proof.artifacts)) for t in p.tasks]" docs/superpowers/plans/YYYY-MM-DD-<feature-name>.md
```

Expect `missing header keys: []` and one line per task, each with at least one box and an artifact or a test. A task that is missing from the list has a heading the parser does not read. Fix the plan and run it again.

**8. Folium check:** The operator reads the plan in Folium. Run `python "${CLAUDE_PLUGIN_ROOT}/scripts/folium_check.py" <plan path>` and fix each problem. The header lines, the task headings, the boxes and the Proof lines keep their exact form.

If you find issues, fix them inline. No need to re-review — just fix and move on. If you find a spec requirement with no task, add the task.

## Execution Handoff

After saving and self-reviewing the plan, link it for the operator to read, and ask the operator to review it and confirm it captures what they want. Wait for that review before any implementation.

**"Plan complete and saved to `docs/superpowers/plans/<filename>.md`, with the rules card at `docs/findings/<plan-slug>/rules-card.md`. Please review both. Does the plan capture what you want?"**

Operator proofs are listed in the plan. Tell the operator how many there are, so they know what they will be asked.

When the operator confirms, the next step is `sidekick:running-plans`. It reads the `Mode:` line, so do not ask how and where again.
