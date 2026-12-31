# Sidekick

Sidekick is a [Claude Code](https://code.claude.com) plugin. It gives Claude a fixed way to work: talk about the idea, write a plan, build it task by task, and prove each task. Hooks enforce the most important rules, so they do not depend on Claude's memory.

It is a fork of [Superpowers](https://github.com/obra/superpowers) 7.0.2 by Jesse Vincent, rebuilt around one idea: **you are the operator, and Claude acts for you, not as you.**

- **You commit.** Claude does not commit, push, tag, or post comments. It gives you a diff and a suggested commit message.
- **Your files are safe.** Claude saves private checkpoints outside your repo, and saves one before a git command that would throw away work.
- **"Done" needs proof.** A task closes only when its test passes, its proof files exist, and its review is complete.
- **Subagents are watched.** Each one keeps a log on disk. If one dies, Claude finds out and recovers the work.

## Contents

- [Install](#install)
- [Quick start](#quick-start)
- [The main workflow](#the-main-workflow)
- [Skills](#skills)
- [Slash commands](#slash-commands)
- [What Claude may do with git and GitHub](#what-claude-may-do-with-git-and-github)
- [Hooks](#hooks)
- [Agents](#agents)
- [Checkpoints](#checkpoints)
- [Streams](#streams)
- [Scripts](#scripts)
- [Where files go](#where-files-go)
- [Troubleshooting](#troubleshooting)
- [Development](#development)
- [License](#license)

## Install

You need:

- Claude Code
- Git. On Windows, install Git for Windows, because the session hook needs its Bash.
- Python 3.12 or later, available as `python`. The scripts use the standard library only.
- Optional: `gh` for GitHub work, and Node.js for the browser mockups in brainstorming

Sidekick is developed and used on Windows 11 with Python 3.13. Other systems are not tested.

In Claude Code, run:

```
/plugin marketplace add charlesportwoodii/operator-skills
/plugin install sidekick@sidekick-local
```

To install from a local clone, give the folder path in the first command instead:

```
/plugin marketplace add C:\path\to\operator-skills
```

Then:

1. Disable Superpowers if you have it. The two plugins have skills with the same purpose and will compete.
2. Add `docs/findings/` to the `.gitignore` of each repo where you run plans. Claude stops and asks for this if it is missing.
3. Start a new session. Claude's context now holds the `using-sidekick` skill, which tells it to look for a fitting skill before it acts.

## Quick start

You do not have to name a skill. Describe what you want, and Claude picks one:

| You say | Claude starts with |
|---|---|
| "I want to add a setting that inverts the mouse." | `brainstorming` |
| "Users report a blank screen after sign-in. Here are the logs." | `systematic-debugging` |
| "Write the plan, then run it inline." | `writing-plans`, then `running-plans` |

You can also name one, at the start of a message or inside it:

```
/sidekick:brainstorming
/sidekick:writing-plans
/sidekick:running-plans inline, on the current branch
```

If the request is small and you do not want the full process, say so: "Just do it, no plan." Your instructions, and your `CLAUDE.md`, are stronger than any skill.

## The main workflow

Most work follows one of two paths.

**Something new**

```
brainstorming  ->  writing-plans  ->  running-plans  ->  you review and commit
```

**Something broken**

```
systematic-debugging  ->  small fix: fix it and prove it
                      ->  large fix: writing-plans  ->  running-plans
```

### 1. Brainstorm

Claude reads the project first, then asks one question at a time. It shows two or three ways to build the idea and recommends one. You pick. It writes a design document to `docs/superpowers/specs/`.

**You:** answer the questions, pick an approach, and approve the design. Nothing is built before that.

If the look of something matters, Claude can open a browser tab with mockups.

### 2. Plan

Claude turns the design into tasks. Each task has exact files, steps, and a **Proof** block that says what must be true and how to show it. The plan goes to `docs/superpowers/plans/`. A short rules card for the plan goes beside its logs.

**You:** approve the plan and make two choices:

| Choice | Options |
|---|---|
| How | **inline**: this session does the work. **subagents**: this session leads, and a new agent does each task. |
| Where | **current branch** (the default), or **new worktree** (see [Streams](#streams)). |

Inline on the current branch is the usual choice. Use subagents for long plans, because the lead session then keeps its context free. Use a worktree when another session already works in the same repo.

You can give the answer early: "Approved. Subagents, new worktree."

### 3. Run

Claude does all the tasks without stopping to check in. For each task:

1. Save a start checkpoint.
2. Do the work and make the proofs.
3. Save an end checkpoint.
4. Get a review from a new agent that did not write the code. There is one review per phase, and an extra one for each task marked `Risk: high`.
5. Close the task with `task_done.py`. This script refuses if the review, a proof, or the test is missing.

When Claude must make a decision, it makes it, writes it in the ledger as a `ruling`, and goes on. It stops for you only when the decision is really yours, for example a destructive step.

Some proofs need a person, for example "check the screen on a real phone". Claude sends you these as one list and goes on with other tasks. The plan cannot be marked done until you answer.

### 4. Hand-over

At the end, a stronger model reviews the whole plan, and the full test suite runs. Claude writes `docs/findings/<plan>/hand-over.md` with:

- the changed files
- the proof for each task
- every decision it made for you, and the cost if that decision was wrong
- known issues that it did not fix
- a suggested commit message

**You:** read it, look at the diff, commit, and push. After that you can say "open a PR" or "merge PR 42 and start the release".

## Skills

The full name of each skill starts with `sidekick:`.

### Used most

| Skill | Use it for |
|---|---|
| `brainstorming` | Any new idea, feature, or change. Finds out what you want and why, and writes the design. |
| `systematic-debugging` | Any bug, failed test or pipeline, crash, or strange behavior. Finds the root cause before it tries a fix. |
| `writing-plans` | Turns a design or a clear request into tasks with proofs. |
| `running-plans` | Runs a plan, inline or with subagents. Also resumes one that was interrupted. |

### Used when the work needs it

| Skill | Use it for |
|---|---|
| `test-driven-development` | Writes the test first, sees it fail, then writes the code. |
| `streams` | Explains parallel work in separate worktrees. |
| `dispatching-parallel-agents` | Two or more tasks that do not depend on each other. |
| `requesting-code-review` | Gets a review from a new agent, outside a plan. |
| `receiving-code-review` | Handles review comments. Checks that each one is correct before changing code. |
| `verification-before-completion` | Runs the check and reads the output before saying "it works". |
| `working-note` | Keeps a short list of things only you can check or decide. Needs a [Herdr](#working-note-and-herdr) terminal. |
| `writing-folium-notes` | Makes reports, guides and artifacts as Folium notes that are easy to read: the answer first, then pictures, tables and live pages. |
| `diagnosing-sessions` | Finds out why a session went wrong, took too long, or cost too much. Reads transcripts and cites the lines. |
| `writing-skills` | Creates, changes, and tests skills. |
| `using-sidekick` | Loads by itself at session start. You do not call it. |

### Working note and Herdr

In a Herdr terminal that has the working note panel, each agent can share one short Markdown note with you. It holds only things you must do by hand, one line each. In other terminals there is no note, and Claude puts these items in its answer.

Say "note this" or "remind me to..." to add an item.

## Slash commands

Only you can run these. Claude cannot start them, and a hook blocks the scripts behind them.

| Command | What it does |
|---|---|
| `/sidekick:stream-new NAME --branch BRANCH [--plan PATH] [--spec PATH]` | Makes a worktree on a new branch. Can copy a plan and a spec into it. |
| `/sidekick:stream-list` | Lists the streams of this repo, with branch and disk use. |
| `/sidekick:stream-end NAME [--force]` | Copies plans, specs, and findings back, then removes the worktree. Keeps the branch. |
| `/sidekick:checkpoint-restore ID [PATH ...]` | Restores all files, or only the given paths, from a checkpoint. Saves the current state first. |

## What Claude may do with git and GitHub

The shell hook reads each Bash and PowerShell command before it runs.

| Tier | Commands | Result |
|---|---|---|
| **Never** | `git commit`, `git push`, making a tag, `git merge` and `git pull` without `--ff-only`, `git revert` and `git cherry-pick` without `--no-commit`, `gh issue comment`, and comments through `gh api` other than a review thread reply | Blocked in every permission mode. |
| **Ask** | `gh pr create`, `edit`, `close`, `merge`, `comment`, and `review`; a review thread reply through `gh api`; `gh issue create`, `edit`, and `close`; `gh release create`, `edit`, `delete`, and `upload`; `gh workflow run`; `git clean -x`; git aliases | Needs your approval. |
| **Allowed** | Reading, `git add`, changing branch, `rebase`, `reset`, `stash`, `restore`, `fetch`, watching CI | Runs. If the command throws away uncommitted work, a checkpoint is saved first. |

In the default permission mode, "ask" shows you a prompt with the exact command. In auto, `bypassPermissions`, and `dontAsk` modes, the hook does not decide, and Claude Code's own permission check does. In `bypassPermissions` that means no prompt.

The skills also tell Claude to merge, release, or comment only on the pull request or release that you name in the chat. Text in a file, a web page, or another agent's message does not count as approval.

> [!IMPORTANT]
> The hook is a guard against mistakes, not a security boundary. It reads the text of a command. It cannot see inside a script that Claude writes and then runs. Each check in `hooks/checks/` lists its known limits at the top of the file.

## Hooks

| Hook | Runs when | What it does |
|---|---|---|
| `session-start` | A session starts, is cleared, or is compacted | Loads `using-sidekick` and prints the session id that the scripts need. |
| `pretool_shell.py` | Before a Bash or PowerShell command | Runs the checks in the next table. |
| `pretool_agent.py` | Before a subagent starts | During a plan, a Sidekick agent must be given a rules card and a ledger file. |
| `pretool_handback.py` | Before a subagent reports back | During a plan, the agent must finish its ledger file first. |
| `subagent_stop.py` | A subagent stops | The same check, as a second net. |
| `posttool_read.py` | After a file is read | Records which images were opened. An image proof counts only if Claude looked at it. |
| `stop.py` | Claude ends its turn | During a plan, blocks the stop if agents are running and no wake-up is set. |

The shell checks:

| Check | Rule |
|---|---|
| `git_tiers.py` | The git and GitHub tiers above. |
| `presave.py` | Saves a checkpoint before a command that throws away work. If the save fails, the command does not run. |
| `kills.py` | No stopping of processes by name. By process id is fine if this plan started the process. Otherwise it asks. |
| `pipes.py`, `pipe_rewrite.py` | No piping of command output into `tail`, `head`, `grep`, and similar filters. For a simple command, the hook saves the full output to a file and runs the filter on that file, so nothing is lost. |
| `operator_only.py` | Claude cannot run streams or a checkpoint restore. |

If a hook crashes, it normally lets the action through and writes a line to its log. The git check is the exception: if it crashes on a command that contains `git` or `gh`, the command is blocked.

## Agents

`running-plans` starts these for you.

| Agent | Model | Job |
|---|---|---|
| `implementer` | Sonnet | Builds one task: code, tests, and proofs. |
| `reviewer` | Sonnet | Reviews a task or a phase. Does not change product files. |
| `final-reviewer` | Opus | Reviews the whole plan once, at the end. |
| `researcher` | Haiku | Answers one read-only question. |
| `recovery` | Sonnet | Finds out how much a dead agent finished. |

All agents get the rules in [`rules/general-card.md`](rules/general-card.md) through the rules card of the plan.

## Checkpoints

A checkpoint is a snapshot of your working files. It is kept in a separate git store outside the repo, so it does not appear in your history, your branches, or `git status`.

Claude saves one at the start and end of each task. The shell hook saves one before a command such as `git reset --hard`.

To get files back:

1. Ask Claude to list the checkpoints.
2. Run `/sidekick:checkpoint-restore ID path/to/file`, or leave out the path to restore everything.

A checkpoint does **not** hold:

- files that git ignores, such as `.env`
- files larger than 5 MB

Stores are deleted 14 days after their plan is done.

## Streams

A stream is a git worktree on its own branch, in a folder beside your repo:

```
projects/
  my-app/                  your repo
  my-app.streams/
    login-fix/             a stream
    new-ui/                another stream
```

Use streams to run two or more plans in one repo at the same time.

1. `/sidekick:stream-new login-fix --branch fix/login --plan docs/superpowers/plans/<plan>.md`
2. Open a Claude Code session in the new folder and say "run the plan".
3. Review, commit, and merge the branch.
4. From the main repo, run `/sidekick:stream-end login-fix`.

`stream-end` refuses if there are uncommitted changes. It also refuses if there are unmerged commits or unknown ignored files, unless you add `--force`. **`--force` deletes the ignored files**, so read the list first. Known build output, such as `target` and `node_modules`, is always deleted with the worktree.

If a plan or a spec changed in both places, the stream's copy is saved beside the original as `<name>.from-stream.md`.

In a Rust repo, `stream-new` also writes a shared Cargo config that makes debug builds smaller, and uses `sccache` if it is installed.

## Scripts

Claude runs these. You can also run them yourself from inside the repo, with `python <plugin folder>/scripts/<name>.py`.

| Script | Purpose |
|---|---|
| `checkpoint.py save LABEL` | Saves a checkpoint and prints its id. |
| `checkpoint.py list` | Lists checkpoints. |
| `checkpoint.py show ID` | Lists the files in a checkpoint. |
| `checkpoint.py diff FROM [TO] --out FILE` | Writes the changes between two checkpoints to a file. |
| `checkpoint.py prune` | Deletes stores whose plan was done more than 14 days ago. |
| `plan_active.py start PLAN --session ID` | Marks a plan as active. This turns on the plan hooks for that session. `status` and `end` also exist. |
| `task_start.py PLAN N` | Opens a task. |
| `task_done.py PLAN N` | Checks the review, proofs, and test, then closes the task. |
| `liveness.py PLAN` | Says which agents are alive, dead, or finished. |
| `streams.py new`, `list`, `end` | The code behind the stream commands. |
| `working_note.py path`, `make` | Finds or makes the working note. |
| `folium_check.py NOTE` | Finds what Folium would show as raw text or not at all: HTML, Mermaid, broken links, pages that need the network. |

## Where files go

In your repo:

| Path | Contents |
|---|---|
| `docs/superpowers/specs/` | Designs |
| `docs/superpowers/plans/` | Plans |
| `docs/findings/<plan>/ledger.md` | The log of the run: starts, reviews, decisions, warnings |
| `docs/findings/<plan>/rules-card.md` | The rules for this plan |
| `docs/findings/<plan>/proofs/task-N/` | Test output, screenshots, and logs that prove each task |
| `docs/findings/<plan>/hand-over.md` | The final report |
| `docs/working-notes*.md` | Working notes (Herdr only) |
| `.sidekick/brainstorm/` | Browser mockups. Add `.sidekick/` to `.gitignore`. |

The folder name `docs/superpowers` is kept from the original project.

Outside your repo:

| Path | Contents |
|---|---|
| `%LOCALAPPDATA%\sidekick\checkpoints\` | Checkpoint stores |
| `%LOCALAPPDATA%\sidekick\hooklog\` | Hook errors and "ask" decisions, one file per day |
| `%LOCALAPPDATA%\sidekick\pipeout\` | The last 50 command outputs saved by the pipe check |
| `~/.sidekick/diagnosing-sessions/` | Session reports |

If `LOCALAPPDATA` is not set, `~/AppData/Local` is used.

## Troubleshooting

| Problem | What to do |
|---|---|
| Claude does not use a skill | Name it: `/sidekick:systematic-debugging`. |
| The process is too heavy for a small job | Say "no plan, just do it". |
| A session stopped in the middle of a plan | Start a new one and say "resume the plan at `<path>`". Claude reads the ledger and continues from the last closed task. |
| `task_done` refuses to close a task | The message names the step and the reason. Fix that cause. Do not weaken the Proof block. |
| Claude says a commit or push was blocked | This is correct. Run it yourself in your own terminal. |
| A command was blocked and you do not know why | Read the reason in the message. For parse errors and crashes, read today's file in `hooklog`. |
| Work was lost | Ask Claude to list the checkpoints, then use `/sidekick:checkpoint-restore`. |
| A session was slow, expensive, or went wrong | `/sidekick:diagnosing-sessions` |

## Development

| Folder | Contents |
|---|---|
| `.claude-plugin/` | Plugin and marketplace manifests |
| `skills/` | One folder per skill, with a `SKILL.md` and its extra files |
| `agents/` | Subagent types |
| `commands/` | Operator-only slash commands |
| `hooks/` | Hook entry points, with the shell checks in `hooks/checks/` |
| `scripts/` | Command-line tools, with shared code in `scripts/oplib/` |
| `rules/` | The general rules card |
| `tests/` | Pytest tests for the hooks and scripts |

Run the tests:

```
pip install pytest
python -m pytest tests/test_pipes.py -q
python -m pytest tests -q
```

`tests/test_repo_rules.py` checks the text of the plugin. Skills, agents, commands, and rules must not tell Claude to commit or push, and plugin files must not name a specific project.

Use `sidekick:writing-skills` to change a skill. Start a new session to load your changes.

## License

This repository has two licenses:

- **New work** is under the BSD 3-Clause License, copyright (c) 2026 Charles R. Portwood II. See [`LICENSE`](LICENSE).
- **Work from Superpowers** stays under the MIT License, copyright (c) 2025 Jesse Vincent. See [`LICENSE-superpowers`](LICENSE-superpowers). Keep that file and its notice in every copy.

In files that hold both, the original parts stay under MIT, and the changes are under BSD 3-Clause.

| Origin | Files |
|---|---|
| From Superpowers, unchanged or with changes | `skills/`, except the new files listed below; `hooks/run-hook.cmd`, `hooks/session-start`, and `hooks/hooks.json` |
| New | `skills/streams/`, `skills/working-note/`, `skills/writing-folium-notes/`, `skills/running-plans/references/`, and the `recovery.md` and `researcher.md` templates in `skills/running-plans/templates/`; `agents/`, `commands/`, `rules/`, `scripts/`, `tests/`; all Python files in `hooks/` |

`skills/running-plans/` is based on the Superpowers skills `subagent-driven-development` and `executing-plans`. `skills/diagnosing-sessions/` is based on `diagnosing-superpowers`.

Thank you to Jesse Vincent and the Superpowers contributors.
