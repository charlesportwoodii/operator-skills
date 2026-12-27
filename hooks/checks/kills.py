"""Kill rule (spec 7.2): stop only the processes this plan launched.

check(commands, session_id) -> ("deny" | "ask", reason) | None

- Kills by name or by filter are denied: taskkill /IM, taskkill /FI, tskill NAME,
  Stop-Process -Name (also -n), Get-Process ... | Stop-Process, pkill, killall,
  wmic process ... delete, and Invoke-CimMethod / Invoke-WmiMethod Terminate.
- A PID that comes from a pipeline variable (`% { Stop-Process -Id $_.Id }`) is a kill by
  selection: denied.
- Kills by PID (taskkill /PID, tskill ID, Stop-Process -Id or a positional id, kill) have no
  opinion when every PID is in the active plan's launched-pids.txt. Otherwise they ask and
  name the PIDs that are not in the list. With no active plan for the session, every PID
  asks. taskkill /S (another machine) and tskill /SERVER always ask: the PID is not local.
- A kill run by a runner (xargs, timeout, find -exec, Start-Process, start, nohup, ...)
  is judged as if it ran directly.

Known limits. This is a string-level check on the command text. It cannot see:
- a PID held in a variable or read from a file (`Stop-Process -Id $p` asks, naming `$p`)
- a kill by method call: `(Get-Process x).Kill()`, `[Diagnostics.Process]::GetProcessById(1).Kill()`
- kills by other programs or languages: `python -c "os.kill(...)"`, `pskill`, `wmic ... call`
  with a PID filter inside a script, Task Manager
- `pwsh -EncodedCommand ...`: the base64 text is not decoded
- kills from scripts the model writes and then runs (`python x.py`, `./stop.sh`, a .ps1 file)
- the source of a pipe into a kill: a bare `kill` or `Stop-Process` with no id is denied,
  whatever feeds it
- a kill that is not the runner's first command word (`xargs sh -c 'kill 1'` is read through
  its `sh -c` text only)
"""
import re

from checks.git_tiers import runner_first_command
from oplib_hook import program_name, strip_prefix
from oplib_state import active_plan, launched_pids

NAME_REASON = ("Do not stop processes by name or filter. Stop only a PID this plan launched "
               "(listed in launched-pids.txt).")
_STOP_NAMES = {"stop-process", "spps", "kill"}
_KILL_WORDS = {"pkill", "killall", "killall5", "taskkill", "tskill", "kill", "stop-process",
               "spps", "wmic", "invoke-cimmethod", "invoke-wmimethod"}
# PowerShell common parameters that take a value in the next token.
_VALUE_FLAGS_FULL = ("-erroraction", "-warningaction", "-errorvariable", "-warningvariable",
                     "-outvariable", "-outbuffer", "-informationaction", "-informationvariable",
                     "-pipelinevariable")
_VALUE_FLAGS_SHORT = {"-ea", "-wa", "-ev", "-wv", "-ov", "-ob", "-infa", "-iv", "-pv"}
_FROM_PIPELINE = re.compile(r"\$_|\$psitem", re.I)
_SIGNAL = re.compile(r"\d+|SIG[A-Z0-9]+|[A-Z]{2,}[0-9]*")


def _split_ids(tok: str) -> list[str]:
    return [p for p in re.split(r"[,\s]+", tok) if p]


def _takes_value(flag: str) -> bool:
    return flag in _VALUE_FLAGS_SHORT or (
        len(flag) >= 4 and any(full.startswith(flag) for full in _VALUE_FLAGS_FULL))


def _taskkill(args: list[str]):
    """Return ("deny", None), ("pids", [..]) or ("remote", [..])."""
    pids = []
    remote = False
    i = 0
    while i < len(args):
        a = args[i].lower()
        flag, colon, _ = a.partition(":")
        if flag in ("/im", "-im", "/fi", "-fi"):
            return "deny", None
        if flag in ("/pid", "-pid"):
            if colon:
                pids.extend(_split_ids(args[i].partition(":")[2]))
                i += 1
            else:
                if i + 1 < len(args):
                    pids.extend(_split_ids(args[i + 1]))
                i += 2
            continue
        if flag in ("/s", "-s"):
            remote = True
            i += 1 if colon else 2
            continue
        if flag in ("/u", "-u", "/p", "-p"):
            i += 1 if colon else 2
            continue
        i += 1
    if not pids:
        return "deny", None
    return ("remote" if remote else "pids"), pids


def _tskill(args: list[str]):
    pids = []
    remote = False
    for a in args:
        low = a.lower()
        if low.startswith(("/", "-")) and len(low) > 1:
            if low[1:].startswith("server"):
                remote = True
            continue
        if a.isdigit():
            pids.append(a)
        else:
            return "deny", None  # a process name
    if not pids:
        return "deny", None
    return ("remote" if remote else "pids"), pids


def _stop(prog: str, args: list[str]):
    pids = []
    i = 0
    listing = False
    while i < len(args):
        raw = args[i]
        a = raw.lower()
        if a.startswith("-") and len(a) > 1:
            flag, colon, _ = a.partition(":")
            if flag in ("-id", "-pid"):
                if colon:
                    pids.extend(_split_ids(raw.partition(":")[2]))
                    i += 1
                else:
                    if i + 1 < len(args):
                        pids.extend(_split_ids(args[i + 1]))
                    i += 2
                continue
            if prog == "kill" and flag in ("-s", "-signal"):
                i += 1 if colon else 2
                continue
            if prog == "kill" and flag == "-n":
                nxt = args[i + 1] if i + 1 < len(args) else ""
                if _SIGNAL.fullmatch(nxt):  # bash: kill -n SIGNAL pid
                    i += 2
                    continue
                return "deny", None  # PowerShell: -n is -Name
            if len(flag) >= 3 and ("-processname".startswith(flag) or "-name".startswith(flag)):
                return "deny", None
            if flag == "-n":  # abbreviation of -Name
                return "deny", None
            if len(flag) >= 3 and "-inputobject".startswith(flag):
                return "deny", None
            if prog == "kill" and flag in ("-l", "-list", "-t"):
                listing = True
            if not colon and _takes_value(flag):
                i += 2  # -ErrorAction Stop: the value is not a pid
                continue
            i += 1  # -Force, -9, -KILL, -Confirm:$false, ...
            continue
        pids.extend(_split_ids(raw))
        i += 1
    if pids:
        return "pids", pids
    if listing:
        return "none", None
    return "deny", None  # no id given: the ids come from a pipe, or the call is empty


def _classify(tokens: list[str]):
    t = strip_prefix(tokens)
    if not t:
        return "none", None
    prog = program_name(t[0])
    args = t[1:]
    low = [a.lower() for a in args]
    if prog in ("pkill", "killall", "killall5"):
        return "deny", None
    if prog == "taskkill":
        return _taskkill(args)
    if prog == "tskill":
        return _tskill(args)
    if prog in _STOP_NAMES:
        return _stop(prog, args)
    if prog == "wmic" and "process" in low and any(
            a in ("delete", "terminate") or "terminate" in a for a in low):
        return "deny", None
    if prog in ("invoke-cimmethod", "invoke-wmimethod") and any("terminate" in a for a in low):
        return "deny", None
    payload = runner_first_command(tokens)  # xargs kill, timeout 5 pkill, find -exec ...
    if payload and program_name(payload[0]) in _KILL_WORDS:
        return _classify(payload)
    return "none", None


def check(commands: list[list[str]], session_id) -> tuple[str, str] | None:
    pids: list[str] = []
    remote = False
    for tokens in commands:
        kind, found = _classify(tokens)
        if kind == "deny":
            return "deny", NAME_REASON
        if kind in ("pids", "remote"):
            pids.extend(found)
            remote = remote or kind == "remote"
    if any(_FROM_PIPELINE.search(p) for p in pids):
        return "deny", NAME_REASON  # the PID comes from a selection, not from the plan
    if not pids:
        return None
    if remote:
        return "ask", ("The operator must approve stopping a process on another machine "
                       "(taskkill /S, tskill /SERVER): " + ", ".join(dict.fromkeys(pids)))
    known = launched_pids(active_plan(session_id))
    unknown = []
    for p in pids:
        if p not in known and p not in unknown:
            unknown.append(p)
    if not unknown:
        return None
    return "ask", ("The operator must approve stopping a process that this plan did not launch "
                   "(not in launched-pids.txt): " + ", ".join(unknown))
