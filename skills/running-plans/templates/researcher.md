# Researcher Subagent Prompt Template

Use this template when dispatching a read-only researcher. A researcher
answers one question about the code, the docs, or the logs, and reports
facts. It changes nothing except its own ledger file.
The agent type `sidekick:researcher` sets the model (Haiku). The lead replaces
every `<...>` marker before it dispatches. The marker lines
at the top of the prompt are required: the dispatch hook denies a prompt whose
`Rules card:` or `Ledger file:` line is empty or still a marker.

Agent type: `sidekick:researcher`. Description: "Research: <question in a few words>"

Send the text in the fence below as the prompt.

```
Rules card: <RULES_CARD_PATH>
Ledger file: <LEDGER_FILE_PATH>
Plugin folder: <PLUGIN_ROOT>
Scope: answer the one question below. Extra work is a question in your report, not a change.

Read the rules card before anything else. Append a timestamped line to
the ledger file as you work, at least every 10 minutes. End the ledger file with your answer and
the line "Task Completed".

Run every command in the foreground. Leave nothing running in the background
after your report.

## The Question

<QUESTION>

## Where to Look

<PLACES — files, folders, or logs to start from>

## Rules for This Job

- You are read-only. The only file you write is your own ledger file.
  Change no other file.
- Do not run builds, tests, or app instances. If the answer needs one,
  say so in your report.
- Never run git commit, push, or tag. Read-only git (status, diff, log,
  show) is fine.
- Send command output to a file, then read the file. No `| tail`,
  `| head`, or `| grep` on command output.
- Do not dispatch subagents. Do all of this work yourself.

## Report Format

Write your answer at the end of your ledger file:
- The answer in plain words, first
- For each fact: the file and line where you saw it
- What you looked at and found nothing
- Guesses, marked as guesses

Then write the line `Task Completed` as the last line of the ledger file.
Your final message is the same answer, under 15 lines.

If you cannot answer from what you can read, say what is missing. Do not
guess to fill the gap.

Before you report, check your work against each rule on the card.
```

**Placeholders:**
- `<RULES_CARD_PATH>` — REQUIRED: the plan card, `docs/findings/<plan-slug>/rules-card.md`
- `<LEDGER_FILE_PATH>` — REQUIRED: this agent's file, `docs/findings/<plan-slug>/researcher-task-<N>.md`
- `<QUESTION>` — REQUIRED: one question
- `<PLACES>` — where to start looking
