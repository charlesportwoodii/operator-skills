# Hand-over

Part of running-plans. Use it when every task is closed. The run ends with a hand-over to the operator, not a merge.

## 1. Whole-plan review

Run `checkpoint.py save "plan end"` and note the id. Write the package: `python "${CLAUDE_PLUGIN_ROOT}/scripts/checkpoint.py" diff <first task start id> <plan end id> --out <file>`. The first task's start checkpoint is the plan's base. Dispatch the `sidekick:final-reviewer` agent (Opus) with the rules card, a ledger file path, the package path, the plan and spec paths, the plan's Review focus section verbatim if it has one, and a pointer to the ledger's `ruling` lines (deferred minors and parked findings), so it can weigh the calls you made. Write `dispatch | plan | reviewer <id> opus, time box <M> min`. Its ledger file is `docs/findings/<plan-slug>/final-reviewer-plan.md`, so `liveness.py` finds it. For the fix wave write `dispatch | plan | implementer <id> sonnet, time box <M> min` and use `implementer-plan.md`. When the plan work ends, write `done | plan | closed`. The prompt needs the same `Rules card:` and `Ledger file:` lines as every dispatch. Start a wake-up after the dispatch.

Sort the findings before you act. The reviewer's severity labels are advice. Grade by effect: what a reasonable person using the work gets if it ships.

- Critical and Important: ONE fix wave. Send the complete list to one implementer (resume the one who knows the code, or dispatch a fresh one), not one fixer per finding. Then one scoped re-review of the fix diff. Residual findings are parked with rulings. There is no second wave.
- Minor: ledger line `ruling | plan | minor (deferred): <one line>` and the hand-over's "Deferred minors" list. They never enter the fix wave.
- A finding you decide not to fix is a ruling: what, why the code stands, and the cost if wrong.

## 2. Full suite and end-to-end

Run the plan's check command in full, and the end-to-end suite if the repo has one. Send output to files under `docs/findings/<plan-slug>/proofs/`, read the files, and write what you saw. A failing suite is fixed in the same one fix wave when it is still open, or it is the first item in the hand-over.

## 3. Operator proofs

If any task still awaits the operator, the plan cannot be marked done. List each in the hand-over with its exact steps and leave the plan's Status as it is. In a Herdr terminal, they must also be in the working note (skill `sidekick:working-note`). This is also the path when every remaining task depends on an operator answer.

## 4. The summary file

Use sidekick:writing-folium-notes: the operator reads this file. Open with what was built and what the operator must do now, and show the proof screenshots of what can be seen. Write `docs/findings/<plan-slug>/hand-over.md`. It holds:

- The changed files, from the checkpoint diff stat (base to latest).
- Each task's proof paths and the one-line `Observed:` summary.
- Parked findings and deferred minors, each with its ruling.
- Every `ruling` line from the ledger, in order, with what it costs if wrong. The list is complete: a ruling that is not in the summary was a decision made in secret.
- Checkpoint ids: plan base, each task's start and done, the latest.
- Open operator steps (proofs, a reinstall, a rebase the operator asked for).
- A suggested commit message: a subject line and a short body. No attribution lines of any kind, no session links.

Send the file to the operator with the file-send tool the harness offers (SendUserFile), with a one-line caption. Do not only name its path.

## 5. Close

1. Run `plan_active.py end --session ID`. It removes the marker and prunes old checkpoints.
2. If the plan ran in a stream (a worktree), tell the operator that `/stream-end` is theirs to run once they have merged.
3. Never commit, push, or tag. The operator reads the diff, commits, and pushes themselves.
4. Open a pull request only if the operator asks. In default mode `gh pr create` goes through the permission prompt, which shows them the exact command; in auto mode Claude Code's own check decides. You may run a rebase they ask for; if a commit needs their signing key, the rebase fails and you hand it back to them.

## 6. Final message

One short message: what was built, the hand-over file path, what the operator must do next, the deaths and parked findings counts. The hand-over file holds the detail.
