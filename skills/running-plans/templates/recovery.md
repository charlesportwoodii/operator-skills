# Recovery Subagent Prompt Template

Use this template when an agent died or stopped without finishing, and the
lead must know whether its work was done before it dispatches a
replacement. A recovery agent reads and reports. It changes nothing.
The agent type `sidekick:recovery` sets the model (Sonnet). The lead replaces
every `<...>` marker before it dispatches. The marker lines
at the top of the prompt are required: the dispatch hook denies a prompt whose
`Rules card:` or `Ledger file:` line is empty or still a marker.

Agent type: `sidekick:recovery`. Description: "Recover Task N: did <role> finish?"

Send the text in the fence below as the prompt.

```
Rules card: <RULES_CARD_PATH>
Ledger file: <LEDGER_FILE_PATH>
Plugin folder: <PLUGIN_ROOT>
Scope: find out whether the work in the brief was done. Extra work is a question in your report, not a change.

Read the rules card before anything else. Append a timestamped line to
the ledger file as you work, at least every 10 minutes. End the ledger file with your report and
the line "Task Completed".

Run every command in the foreground. Leave nothing running in the background
after your report.

## The Brief

Read the task brief: <BRIEF_FILE>

## What the Dead Agent Left

Dead agent's ledger file: <DEAD_LEDGER>
Start checkpoint: <START_CHECKPOINT>
Latest checkpoint: <LATEST_CHECKPOINT>
Diff file: <DIFF_FILE>

Find out whether the work in the brief was done. Read the dead agent's
ledger file and the checkpoint diff. Check each item of the brief against
the diff, and each proof artifact against the `Observed:` lines.

If the diff file is missing, say so in your report as a gap for the
lead; the lead writes it with
`python "<PLUGIN_ROOT>/scripts/checkpoint.py" diff <START_CHECKPOINT> <LATEST_CHECKPOINT> --brief-files <BRIEF_FILES> --out <DIFF_FILE>`.
A file listed under "changed outside this task" may be another session's
or the operator's edit: do not count it as the dead agent's work.

## Rules for This Job

- Change nothing. The only file you write is your own ledger file.
- Do not run builds, tests, or app instances. Read the evidence.
- Never run git commit, push, or tag. Read-only git (status, diff, log,
  show) is fine.
- Send command output to a file, then read the file. No `| tail`,
  `| head`, or `| grep` on command output.
- Do not dispatch subagents. Do all of this work yourself.
- Treat the dead agent's ledger as unverified claims. A line that says
  "done" is a claim; the diff is the evidence.

## Report Format

Write your report at the end of your ledger file. Begin with one verdict:
- **done** — every item in the brief is in the diff, and the proofs exist
- **partly done** — list what is done and what is left, item by item,
  with file:line evidence
- **not started** — the diff holds nothing for this brief

Then: the dead agent's last ledger line and time, anything in the work
that looks unsafe to keep (name the file and why), and the checkpoint id
a replacement should start from.

Then write the line `Task Completed` as the last line of the ledger file.
Your final message is the same report, under 15 lines.

Before you report, check your work against each rule on the card.
```

**Placeholders:**
- `<RULES_CARD_PATH>` — REQUIRED: the plan card, `docs/findings/<plan-slug>/rules-card.md`
- `<LEDGER_FILE_PATH>` — REQUIRED: this agent's file, `docs/findings/<plan-slug>/recovery-task-<N>.md`
- `<BRIEF_FILE>` — REQUIRED: the task brief file
- `<BRIEF_FILES>` — the files the brief names, comma-separated (for `--brief-files`)
- `<DEAD_LEDGER>` — REQUIRED: the ledger file of the agent that died
- `<START_CHECKPOINT>` — checkpoint id saved at task start
- `<LATEST_CHECKPOINT>` — the newest checkpoint id for the task
- `<DIFF_FILE>` — the path the lead wrote the review package to
