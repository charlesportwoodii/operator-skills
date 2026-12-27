---
description: Restore files from a checkpoint. Operator only.
argument-hint: "CHECKPOINT_ID [PATH ...]"
disable-model-invocation: true
allowed-tools: Bash(python:*), Bash(SIDEKICK_RESTORE=1 python:*)
---

Output of the script:

!`SIDEKICK_RESTORE=1 python "${CLAUDE_PLUGIN_ROOT}/scripts/checkpoint.py" restore $ARGUMENTS`

The script saves a checkpoint named before-restore first, then restores.

Report the script output above as it is. Do nothing else: run no command, read no file, change no file, and make no commit.

If the output above shows that the hook denied the pre-run step, tell the operator to run the same command themselves in the prompt, with the `!` prefix (use the plugin folder path in place of `${CLAUDE_PLUGIN_ROOT}` if the shell does not know it):

`! SIDEKICK_RESTORE=1 python "${CLAUDE_PLUGIN_ROOT}/scripts/checkpoint.py" restore $ARGUMENTS`
