---
name: streams
description: Use when the operator wants parallel lines of work in one repo, or when you work inside a stream folder and need to know what a stream is and who manages it.
---

# Streams

## What a stream is

A stream is a git worktree on its own branch, kept beside the repo. It lives in
`<repo-parent>/<repo>.streams/NAME`. Use one stream per line of work that must not
mix with another.

## Who runs what

Only the operator runs the stream commands:

- `/stream-new NAME --branch B [--plan P] [--spec S]` makes the stream.
- `/stream-list` lists the streams of the repo.
- `/stream-end NAME [--force]` ends a stream. It copies the plans, specs and
  `docs/findings` back to the root branch first.

You never run these commands, and you never run `git worktree` yourself. If a task
needs a new stream or the end of one, ask the operator to run the command. The scripts
never commit and never delete a branch.

## When you work in a stream

A lead in a stream works as in any repo:

- Use the same skills: sidekick:brainstorming, sidekick:writing-plans, sidekick:running-plans.
- Use the stream folder as the repo root. Plans, specs, ledgers and proofs go under
  that folder's `docs/`.
- Take checkpoints with `python "${CLAUDE_PLUGIN_ROOT}/scripts/checkpoint.py" save "<label>"`.
  They work the same in a stream.
- Do not change the branch. Do not switch to the root checkout.

## Hand-over

When the plan is done, follow the hand-over in sidekick:running-plans. The operator
reviews the work, commits it, and then runs `/stream-end`.

## Red flags

- You are about to run `git worktree add` or `git worktree remove`. Stop. Ask the operator.
- You are about to edit a file in the root checkout from inside a stream. Stop.
