---
description: Make a new stream (git worktree on a new branch). Operator only.
argument-hint: "NAME --branch BRANCH [--plan PATH] [--spec PATH]"
disable-model-invocation: true
allowed-tools: Bash(python:*)
---

Output of the script:

!`python "${CLAUDE_PLUGIN_ROOT}/scripts/streams.py" new $ARGUMENTS`

Report the script output above as it is. Do nothing else: run no command, read no file, change no file, and make no commit.

If the output above shows that the hook denied the pre-run step, tell the operator to run the same command themselves in the prompt, with the `!` prefix (use the plugin folder path in place of `${CLAUDE_PLUGIN_ROOT}` if the shell does not know it):

`! python "${CLAUDE_PLUGIN_ROOT}/scripts/streams.py" new $ARGUMENTS`
