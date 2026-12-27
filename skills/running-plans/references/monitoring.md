# Monitoring Dispatched Agents

Part of running-plans. Use it after every dispatch and on every wake-up.

## The wake-up rule

While any agent is out, never end a turn without a wake-up of your own set for 5 minutes. Two ways:

- Bash with `run_in_background: true` and the command `sleep 300`.
- A Monitor with an until-loop that waits on a condition (for example, a ledger file that now ends with `Task Completed`).

The Stop hook reads the session's background tasks and scheduled wake-ups. If an agent is running and none is pending, it blocks the stop and names the action. After 2 blocks in a row it lets the stop through and writes a warning to the ledger. Do not rely on that escape: start the wake-up.

**Pause rule:** when no agent is out and every open task is awaiting the operator, set no wake-up. End the turn with one message that lists what you need from the operator; their reply resumes the run. Do not keep a timer running only to wait for the operator.

Never poll with shorter waits, and never sit in one silent, open-ended wait. While you have local work (ledger lines, writing the next review package, reading reports), do it. When you are idle, wait with the wake-up.

## On each wake-up

1. Run `python "${CLAUDE_PLUGIN_ROOT}/scripts/liveness.py" PLAN`.
2. Read one line per open dispatch: `<agent id> <role> <scope> alive|dead|finished <minutes since last change>`.
3. Handle each:
   - `finished`: the agent's ledger file ends with `Task Completed`. Read the report and go on (task loop step 3). A finished agent that still shows as running in the harness is stopped with TaskStop.
   - `alive`: leave it. Its ledger file or transcript changed inside its time box.
   - `dead`: nothing changed past the time box. Follow [recovery.md](recovery.md).
4. Post one status line to the operator: tasks done, agents running, deaths.
5. If any agent is still out, start the next wake-up before you end the turn.

## Time box

- Default 15 min. Write the box in the dispatch line: `time box <M> min`. Use 20 to 40 min for large tasks and say so in the line.
- An agent writes `expect <M> min` in its ledger file before a command that takes over 5 min. The window then reaches at least the note time plus 50 percent of M.
- A long quiet build still grows the agent's transcript, so it is not taken for dead.

## Tell every agent

- Write a ledger line at least every 10 minutes.
- Before a long command, write `expect <M> min`.
- Run every command in the foreground. Leave no background work running after the report.
- End the ledger file with the report and the line `Task Completed`.

## Reviewers that keep running

A reviewer that leaves background work (for example mutation runs) after its report is stopped with TaskStop once the report is complete. Write a `warning` line. If the reviewer is needed for a re-review, resume it or replace it. Tell reviewers in the prompt to run everything in the foreground.

## Implementers that write no ledger lines

An agent that works but writes no ledger lines can look dead when only its ledger is checked. `liveness.py` also reads its transcript, so check the script's verdict before you call it dead. If an agent writes no lines in a round, write a `warning` line and tell it again in the next dispatch.

## Two deaths

If the same task loses two agents, tell the operator in the status line, then split the task, raise the time box, or ask the operator before a third dispatch.

## Wake-up and compaction

The wake-up outlives a compaction only through the ledger. After a compaction, re-read the rules card and the ledger, run `liveness.py PLAN`, and start a new wake-up if any agent is out.
