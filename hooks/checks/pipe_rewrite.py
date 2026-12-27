"""Rewrite `X | tail -20` so the output goes to a file first (spec 7.2, pipe rule).

The model keeps writing pipes into tail, head, grep and the like, whatever the rules say. A deny
costs a turn and the command runs again. So when the pipe rule is the only objection, the hook
gives the same command back with the left side's output saved to a file and the filter run on
that file:

  Bash:        { X; } > "F"; cat "F" | tail -20
  PowerShell:  X > "F"; Get-Content "F" | Select-Object -Last 20

rewrite(command, tool, out_file) -> new command text, or None when the command is not a plain
case. Only stdout goes to the file, as in the original pipe; stderr still shows. The caller
checks the new text again with every check and keeps the deny if anything objects.

Not rewritten (the deny stays): text with a newline, a heredoc or here-string, a `|` inside
$( ), ( ) or { }, a backslash before a `|`, or a left side that is empty.
"""
from oplib_hook import split_commands
from checks import pipes


def top_level_pipes(text: str, tool: str):
    """Indexes of single `|` outside quotes and brackets, or None if the text is not plain."""
    out, depth, i, quote = [], 0, 0, None
    escape = "`" if tool == "PowerShell" else "\\"
    while i < len(text):
        c = text[i]
        if quote:
            if c == escape and quote == '"' and i + 1 < len(text):
                i += 2
                continue
            if c == quote:
                quote = None
            i += 1
            continue
        if c == escape and i + 1 < len(text):
            if text[i + 1] == "|":
                return None
            i += 2
            continue
        if c in "'\"":
            quote = c
        elif c in "({":
            depth += 1
        elif c in ")}":
            depth -= 1
        elif c == "|":
            if text[i + 1:i + 2] == "|" or text[i - 1:i] == "|":
                i += 2 if text[i + 1:i + 2] == "|" else 1
                continue
            if depth != 0:
                return None
            out.append(i)
        i += 1
    if quote or depth != 0:
        return None
    return out


def _first_command(segment: str):
    cmds = split_commands(segment)
    return cmds[0] if cmds else []


def rewrite(command: str, tool: str, out_file: str):
    if "\n" in command or "<<" in command or "@'" in command or '@"' in command:
        return None
    try:
        cuts = top_level_pipes(command, tool)
        if not cuts:
            return None
        bounds = [-1] + cuts + [len(command)]
        segs = [command[bounds[k] + 1:bounds[k + 1]] for k in range(len(bounds) - 1)]
        k = next((n for n in range(1, len(segs)) if pipes._runs_filter(_first_command(segs[n]))),
                 None)
    except ValueError:
        return None
    if k is None:
        return None
    left = "|".join(segs[:k]).strip()
    right = "|".join(segs[k:]).strip()
    if not left or not right:
        return None
    if tool == "PowerShell":
        return f'{left} > "{out_file}"; Get-Content "{out_file}" | {right}'
    return f'{{ {left}; }} > "{out_file}"; cat "{out_file}" | {right}'
