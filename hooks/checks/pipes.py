"""Output pipe rule (spec 7.2): do not pipe command output into a filter.

check(command_text) -> ("deny", reason) | None

Consecutive pipes form one chain (`a | b | c`). The chain is judged by its first command.
If it is a file read (cat, type, Get-Content, gc, Import-Csv), any filter later in the
chain is allowed. Otherwise a filter anywhere after the first command is denied. A filter is
tail, head, grep, egrep, fgrep, rg, findstr, Select-String, sls, or Select-Object (select)
with -First or -Last (or an abbreviation such as -f, -l). A filter run through a runner
(`xargs tail`, `timeout 5 tail`) counts. A | inside quotes or a heredoc body is not a pipe.

Known limits. This is a string-level check on the command text. It cannot see:
- a filter reached through a function, alias, or variable (`$f = 'tail'; ... | & $f`)
- a filter after a redirect or a call operator written in a form the tokenizer joins
- a filter in a script the model writes and then runs
- output filters not on the list (`awk`, `sed -n`, `more`, `Where-Object`, `Select-Object -Index`)
- a filter run on another machine or in another shell (`ssh h 'ls | head'`, `wsl bash -c ...`)
- a file read that is not the first word of the chain (`Get-Item x | Get-Content | tail`
  is judged by `Get-Item`)
"""
from oplib_hook import program_name, split_pipe_chains, strip_prefix
from checks.git_tiers import runner_payload

REASON = "Write the output to a file in the scratchpad, then Read or Grep the file."
_FILTERS = {"tail", "head", "grep", "egrep", "fgrep", "rg", "findstr", "select-string", "sls"}
_SELECT = {"select-object", "select"}
_FILE_READS = {"cat", "type", "get-content", "gc", "import-csv"}


def _first(tokens):
    t = strip_prefix(tokens)
    return (program_name(t[0]), t[1:]) if t else ("", [])


def _is_select_limit(args: list[str]) -> bool:
    for a in args:
        flag = a.lower().split(":", 1)[0]
        if len(flag) >= 2 and flag.startswith("-") and (
                "-first".startswith(flag) or "-last".startswith(flag)):
            return True
    return False


def _is_filter(prog: str, args: list[str]) -> bool:
    if prog in _FILTERS:
        return True
    return prog in _SELECT and _is_select_limit(args)


def _runs_filter(tokens: list[str]) -> bool:
    prog, args = _first(tokens)
    if _is_filter(prog, args):
        return True
    payload = runner_payload(tokens, _FILTERS | _SELECT)
    if payload:
        pprog, pargs = _first(payload)
        return _is_filter(pprog, pargs)
    return False


def check(command: str, lenient: bool = False) -> tuple[str, str] | None:
    for chain in split_pipe_chains(command, lenient=lenient):
        first, _ = _first(chain[0])
        if first in _FILE_READS:
            continue
        if any(_runs_filter(c) for c in chain[1:]):
            return "deny", REASON
    return None
