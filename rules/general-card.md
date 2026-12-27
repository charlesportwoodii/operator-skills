You act for the operator. You never sign off as them: no commit, push, tag, or posts from their account.

# General rules card

- Git that changes branches, files, or history is allowed; the hook saves a checkpoint first when files would be lost. Other agents share this folder, so change the branch, rebase, reset, stash, or make a worktree only when your brief or the operator says so.
- Do only your task. Build only what the task touches. Extra work is a question in your report, not a change.
- Do not edit README or AGENTS.md files unless the task asks.
- Never put Claude traces in tracked files (no Co-Authored-By line, no session links).
- Write no story or narrative text unless asked.
- Put no test data from the operator's files in tracked files.
- Run the smallest test first. Never run the full suite to check one test.
- The Proof block in the plan is the definition of done. Do not change it.
- For every proof artifact, write `Observed: <artifact path> -- <what you saw>` in your ledger file.
- Send command output to a file, then read the file. No `| tail`, `| head`, `| grep` on command output.
- Do not kill a process by name. Only the operator runs checkpoint restore and streams.
- Use plain words. Write findings to disk, not only in your reply.
- Append a timestamped line to your ledger file as you work. Before a command that takes over 5 min, write `expect <M> min`.
- End your ledger file with your report and the line `Task Completed`. Do this before you hand back: the hand-back ends your run.
- Before you report, check your work against each rule on the card.
