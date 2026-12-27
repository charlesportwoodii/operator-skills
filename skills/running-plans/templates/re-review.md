# Scoped Re-Review Prompt Template

Use this template when dispatching a re-review after the fix round. The
re-reviewer verifies the findings were addressed and checks the fix diff for
new breakage. It is not a fresh review — the full review already happened.
There is one fix round and one scoped re-review. Findings still open after
it are parked by the lead with a ruling; they do not start another round.
The agent type `sidekick:reviewer` sets the model (Sonnet). The lead replaces
every `<...>` marker before it dispatches. The marker lines
at the top of the prompt are required: the dispatch hook denies a prompt whose
`Rules card:` or `Ledger file:` line is empty or still a marker.

**Purpose:** Verify each finding from the previous review was addressed, and
that the fix itself broke nothing.

Agent type: `sidekick:reviewer`. Description: "Re-review Task N fix round"

Send the text in the fence below as the prompt.

```
Rules card: <RULES_CARD_PATH>
Ledger file: <LEDGER_FILE_PATH>
Plugin folder: <PLUGIN_ROOT>
Scope: the findings list and the fix diff for Task N. Extra work is a question in your report, not a change.

Read the rules card before anything else. Append a timestamped line to
the ledger file as you work, at least every 10 minutes. Before any command you expect to take over
5 min, write "expect <M> min" in the ledger file. End the ledger file
with your report and the line "Task Completed".

Run every command in the foreground. Leave nothing running in the background
after your report.

You are re-reviewing one task's fix round. A previous review produced
findings; an implementer has attempted to fix them. Your job is to
verdict each finding and inspect the fix diff — nothing else.

## The Task

Read the task brief: <BRIEF_FILE>

## The Findings Under Verification

<FINDINGS>

## The Fix

Read the implementer's report (the fix report is appended at the end of
its ledger file): <IMPLEMENTER_LEDGER>

**Fix base checkpoint:** <FIX_BASE_CHECKPOINT> (the end checkpoint the previous review saw)
**Fix end checkpoint:** <FIX_END_CHECKPOINT>
**Diff file:** <DIFF_FILE>

Read the diff file once — it contains a stat summary and the fix diff
with surrounding context. Do not re-run the checkpoint script. If the
diff file is missing, say so in your report as a gap for the lead; the
lead writes it with
`python "<PLUGIN_ROOT>/scripts/checkpoint.py" diff <FIX_BASE_CHECKPOINT> <FIX_END_CHECKPOINT> --brief-files <BRIEF_FILES> --out <DIFF_FILE>`.

Your review is read-only on this checkout. The only file you write is
your own ledger file. Change no product file and no proof. Never run git
commit, push, or tag; no worktree or branch change.

## You Do Not Dispatch Subagents

Do all of this review yourself. Never spawn a subagent to review part
of the diff, and never spawn another reviewer for a second opinion.
This process already provides every review seat the work gets; a
reviewer you spawn duplicates one of them at full cost, and its
verdict counts for nothing. If the diff feels too large for one
pass, review it in passes yourself and say so in your report.

## Scope

Your scope is the findings list and the fix diff. Verdict every finding.
Inspect the fix diff for new problems the fix itself introduced. Do NOT
re-review code the fix did not touch: if you notice an issue entirely
outside the fix diff, report it under Out-of-Scope Observations — it
does not block this task and does not extend the loop. A broad
whole-plan review happens after all tasks are complete.

## Tests

The implementer re-ran the tests covering the amended code and appended
the results to its ledger file. Treat the report as unverified claims:
confirm the fix report names the covering tests and shows their output,
and verify the claims against the diff. Do not re-run the suite to
confirm their report. Run a test only when reading the code raises a
specific doubt that no existing run answers — and then a focused test,
never a package-wide suite.

## Output Format

Your final message is the report itself: begin directly with the first
finding's verdict. Every line is a verdict, a finding with file:line,
or a check you ran — no preamble, no process narration.

### Finding Verdicts

For each finding in The Findings Under Verification, in order:
- **<finding one-liner>** — ADDRESSED | NOT ADDRESSED, with file:line
  evidence. "Attempted" is not addressed: the specific defect must no
  longer exist.

### New Breakage in the Fix Diff

Anything the fix itself broke or introduced, with severity
(Critical/Important/Minor) and file:line. "None" if clean.

### Out-of-Scope Observations

Issues you noticed entirely outside the fix diff. Non-blocking; the
lead ledgers these for the final review. "None" if none.

### Verdict

**Fix round:** [All findings addressed, no new Critical/Important
breakage | Findings remain open] — list the open ones. The lead parks
open findings with a ruling; do not ask for another round.

Write this report at the end of your ledger file, then the line
`Task Completed`.

Before you report, check your work against each rule on the card.
```

**Placeholders:**
- `<RULES_CARD_PATH>` — REQUIRED: the plan card, `docs/findings/<plan-slug>/rules-card.md`
- `<LEDGER_FILE_PATH>` — REQUIRED: this agent's file, `docs/findings/<plan-slug>/reviewer-task-<N>-fix.md`
- `<BRIEF_FILE>` — the task brief file (same file the implementer worked from)
- `<BRIEF_FILES>` — the files the brief names, comma-separated (for `--brief-files`)
- `<FINDINGS>` — the Critical/Important findings and spec gaps from the
  previous review, copied verbatim, one per bullet
- `<IMPLEMENTER_LEDGER>` — the implementer's ledger file (fix report appended)
- `<FIX_BASE_CHECKPOINT>` — the end checkpoint the previous review saw
- `<FIX_END_CHECKPOINT>` — the checkpoint the implementer saved after the fix
- `<DIFF_FILE>` — the path the lead wrote the fix diff to
  (`checkpoint.py diff <FIX_BASE_CHECKPOINT> <FIX_END_CHECKPOINT> --brief-files ... --out <file>`)

**Re-reviewer returns:** per-finding verdicts (ADDRESSED / NOT ADDRESSED),
new breakage in the fix diff, out-of-scope observations, and a round verdict.
