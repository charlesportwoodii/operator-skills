# Recovery and Resume

Part of running-plans. Two cases: an agent died, or the lead lost its place.

## A dead agent

`liveness.py` says `dead` when neither the agent's ledger file nor its transcript changed past its time box.

1. Stop the agent with TaskStop, and only the processes it started. Never kill by name. PIDs the plan launched are in `launched-pids.txt`.
2. Write `death | task N | <agent id> <what liveness showed>`.
3. Save a checkpoint: `checkpoint.py save "task N death"`. Write the id in a `checkpoint` line.
4. Decide what the state is.
   - **Clear** (the dead ledger shows how far it got, and the checkpoint diff matches): dispatch a fresh agent of the same role with the same brief, the dead agent's ledger file path, and the diff since the task's start checkpoint (`checkpoint.py diff <start id> <latest id> --brief-files "<file,file,...>" --out FILE`, comma-separated). Tell it to continue, not restart.
   - **Unclear:** dispatch a recovery agent first ([../templates/recovery.md](../templates/recovery.md), type `sidekick:recovery`). Its job is to find out whether the work was done. It reads and reports; it changes nothing. Then act on its report.
5. Write the `replace` line first (`replace | task N | <dead agent id> replaced by <new agent id>`), then the new `dispatch` line.
6. Start the wake-up.

Two deaths on one task: tell the operator in the status line, then change something before a third dispatch: split the task, raise the time box, or ask the operator. Never dispatch a third identical agent.

## An agent that finished without its file

If the Stop hook let an agent stop with `ledger missing`, the agent's report came back as text. Write its ledger file from that text, end it with `Task Completed`, and continue.

## A resumed agent

When you send findings or fixes to an agent that is still known (fix rounds, re-reviews), resume it and write a new line: `dispatch | task N | implementer <agent id> sonnet (resumed), time box <M> min`. A resumed agent is alive again from that line. If the agent cannot be resumed, replace it: a fresh agent gets the brief path, the old ledger path, and the findings.

## Resume

Use this when the ledger already exists at the start of a run, and after every compaction.

1. Read the rules card, then the ledger, before anything else.
2. If the first line names another plan, it is another plan's ledger. Leave it and start your own.
3. A task with a `done` line is finished. Do not redo it. A task whose last line is a `dispatch` or `checkpoint` is open: run `liveness.py PLAN`, handle the agents, and go on from the last line.
4. A task whose last line is a review line is mid-loop. Resume at the next step: a fix round after `review` with findings, `task_done.py` after `review-clean`.
5. A `start` checkpoint with no later line, and no live agent: run `task_start.py PLAN N --restart`.
6. Check that the plan is marked active: `plan_active.py status --session ID`. If not, run `plan_active.py start PLAN --session ID`.
