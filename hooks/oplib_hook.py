"""Shared helpers for the hooks: read input, emit decisions, split shell commands.

A hook that prints nothing and exits 0 has no opinion.
"""
import json
import re
import sys

MAX_DEPTH = 6

SHELLS = {"bash", "sh", "zsh", "dash", "pwsh", "powershell", "cmd"}
_BASH_LIKE = {"bash", "sh", "zsh", "dash"}
_PWSH = {"pwsh", "powershell"}
_EVAL = {"eval", "iex", "invoke-expression"}
_KEYWORDS = {"if", "then", "else", "elif", "do", "while", "until", "for", "!", "case"}
_PREFIX_WORDS = {"command", "env", "sudo", "time", "exec", "nohup", "builtin"} | _KEYWORDS
_ASSIGN = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=")


def read_input() -> dict:
    return json.loads(sys.stdin.read())


def log_failure(hook: str, error) -> None:
    """One line in hooklog/<date>.log. Never raises. Needs scripts/ on sys.path."""
    try:
        import datetime
        from oplib.paths import state_root
        folder = state_root() / "hooklog"
        folder.mkdir(parents=True, exist_ok=True)
        stamp = datetime.datetime.now().isoformat(timespec="seconds")
        text = error if isinstance(error, str) else f"{type(error).__name__}: {error}"
        line = f"{stamp} {hook}: {text}".replace("\n", " ")
        with open(folder / f"{datetime.date.today().isoformat()}.log", "a",
                  encoding="utf-8", newline="\n") as f:
            f.write(line + "\n")
    except Exception:
        pass


def _emit(obj):
    sys.stdout.write(json.dumps(obj))
    sys.stdout.flush()
    sys.exit(0)


def deny(reason: str):
    _emit({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                  "permissionDecision": "deny",
                                  "permissionDecisionReason": reason}})


def ask(reason: str):
    _emit({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                  "permissionDecision": "ask",
                                  "permissionDecisionReason": reason}})


def block(reason: str):
    _emit({"decision": "block", "reason": reason})


def program_name(tok: str) -> str:
    """Lower-case base name of a program token, without .exe."""
    name = tok.replace("\\", "/").rsplit("/", 1)[-1].lower()
    for suffix in (".exe", ".cmd", ".bat"):
        if name.endswith(suffix):
            return name[:-len(suffix)]
    return name


def strip_prefix_ex(tokens: list[str]):
    """Drop leading NAME=value words, shell keywords and wrapper words such as
    env or sudo. Returns (rest, names of the dropped assignments)."""
    i = 0
    names = []
    while i < len(tokens):
        m = _ASSIGN.match(tokens[i])
        if m:
            names.append(m.group(1))
        elif program_name(tokens[i]) not in _PREFIX_WORDS:
            break
        i += 1
    return tokens[i:], names


def strip_prefix(tokens: list[str]) -> list[str]:
    return strip_prefix_ex(tokens)[0]


# ---------------------------------------------------------------- preprocessing

def _in_quotes(text: str) -> bool:
    q = None
    for ch in text:
        if q:
            if ch == q:
                q = None
        elif ch in "'\"":
            q = ch
    return q is not None


def find_substitutions(text: str) -> list[str]:
    """Inner text of each $( ... ) in text."""
    out = []
    i = 0
    while True:
        i = text.find("$(", i)
        if i < 0:
            return out
        depth, j = 1, i + 2
        while j < len(text) and depth:
            if text[j] == "(":
                depth += 1
            elif text[j] == ")":
                depth -= 1
            j += 1
        out.append(text[i + 2:j - 1] if depth == 0 else text[i + 2:])
        i = j


_HEREDOC = re.compile(r"(?<!<)<<(?!<)(-?)[ \t]*([\"']?)([A-Za-z_][\w-]*)\2")
_PIPE_SHELL = re.compile(r"\|\s*(?:sudo\s+)?(?:bash|sh|zsh|dash|pwsh|powershell|cmd)\b", re.I)
_HERE_SQ = re.compile(r"@'[ \t]*\r?\n.*?\r?\n'@", re.S)
_HERE_DQ = re.compile(r"@\"[ \t]*\r?\n(.*?)\r?\n\"@", re.S)


def _feeds_shell(line: str, start: int, end: int) -> bool:
    seg = re.split(r"&&|\|\||[;|&(]", line[:start])[-1].split()
    seg = strip_prefix(seg)
    if seg and program_name(seg[0]) in SHELLS:
        return True
    return bool(_PIPE_SHELL.search(line[end:]))


def _preprocess(cmd: str):
    """Join line continuations; drop heredoc and here-string bodies (data).
    A heredoc that feeds a shell keeps its body, which then reads as commands.
    Returns (text, extra command texts found in expanding bodies)."""
    cmd = re.sub(r"\\\r?\n", " ", cmd)
    cmd = re.sub(r"`\r?\n", " ", cmd)
    extras: list[str] = []

    def dq_here(m):
        extras.extend(find_substitutions(m.group(1)))
        return '""'

    cmd = _HERE_SQ.sub("''", cmd)
    cmd = _HERE_DQ.sub(dq_here, cmd)

    lines = cmd.split("\n")
    out: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        out.append(line)
        i += 1
        marks = [m for m in _HEREDOC.finditer(line) if not _in_quotes(line[:m.start()])]
        for m in marks:
            dash, quote, word = m.group(1), m.group(2), m.group(3)
            keep = _feeds_shell(line, m.start(), m.end())
            while i < len(lines):
                body = lines[i]
                i += 1
                check = body.rstrip("\r")
                check = check.lstrip("\t") if dash else check
                if check.strip() == word:
                    break
                if keep:
                    out.append(body)
                elif not quote:
                    extras.extend(find_substitutions(body))
    return "\n".join(out), extras


# -------------------------------------------------------------------- tokenizer

_ESCAPES = ("\\", "`", "^")  # bash, PowerShell, cmd


class Redirect(str):
    """A token that starts with an unquoted redirect: `>`, `2>&1`, `>>file`. Quoted text
    such as '>v1' is an ordinary token."""


def _tokenize(cmd: str, lenient: bool, pipes: list | None = None):
    """Split on && || ; | & newline { } and unquoted ( ) and backtick.
    Single and double quotes group. Backslash is literal (Windows paths),
    except before a double quote inside double quotes. The & in >& and &> and the
    | in >| belong to the redirect and do not split, unless the > or & is escaped. Raises ValueError on
    an unbalanced quote unless lenient (the quote then runs to the end).
    If pipes is a list, the index of each command that follows a single | is
    appended to it (the left side is the command before it).
    Returns (commands, substitution texts found inside double quotes)."""
    commands: list[list[str]] = []
    subs: list[str] = []
    cur: list[str] = []
    buf: list[str] = []
    has = False
    quoted = redirect = False  # state of the token in buf
    arrays = 0  # open @( ... ) PowerShell arrays; their parens do not split
    i, n = 0, len(cmd)

    def end_token():
        nonlocal buf, has, quoted, redirect
        if has:
            text = "".join(buf)
            cur.append(Redirect(text) if redirect else text)
        buf, has, quoted, redirect = [], False, False, False

    def end_command():
        nonlocal cur
        end_token()
        if cur:
            commands.append(cur)
        cur = []

    while i < n:
        c = cmd[i]
        if c == "'":
            j = cmd.find("'", i + 1)
            if j < 0:
                if not lenient:
                    raise ValueError("unbalanced single quote")
                j = n
            buf.append(cmd[i + 1:j])
            has = quoted = True
            i = j + 1
        elif c == '"':
            has = quoted = True
            i += 1
            while True:
                if i >= n:
                    if not lenient:
                        raise ValueError("unbalanced double quote")
                    break
                d = cmd[i]
                if d == '"':
                    i += 1
                    break
                if d in "\\`" and i + 1 < n and cmd[i + 1] == '"':
                    buf.append('"')
                    i += 2
                    continue
                if d == "$" and cmd[i + 1:i + 2] == "(":
                    subs.extend(find_substitutions(cmd[i:]) [:1])
                buf.append(d)
                i += 1
        elif c in " \t":
            end_token()
            i += 1
        elif c == "#" and not has:
            # a token-leading # starts a comment to the end of the line
            j = cmd.find("\n", i)
            i = n if j < 0 else j
        elif c == "@" and not has and cmd[i + 1:i + 2] == "(":
            end_token()
            arrays += 1
            i += 2
        elif c == ")" and arrays:
            end_token()
            arrays -= 1
            i += 1
        elif c in "\r\n;(`)}":
            end_command()
            i += 1
        elif c == "{":
            if buf and buf[-1].endswith(("$", "@")):
                j = cmd.find("}", i)
                j = n - 1 if j < 0 else j
                buf.append(cmd[i:j + 1])
                i = j + 1
            else:
                end_command()
                i += 1
        elif c == "$" and cmd[i + 1:i + 2] == "(":
            end_command()
            i += 2
        elif (has and c in "&|" and cmd[i - 1] in (">" if c == "|" else "<>")
              and cmd[i - 2:i - 1] not in _ESCAPES and cmd[i + 1:i + 2] not in ("&", "|")):
            buf.append(c)
            i += 1
        elif c == "&" and cmd[i + 1:i + 2] == ">" and cmd[i - 1:i] not in _ESCAPES:
            end_token()
            buf, has, redirect = ["&"], True, True
            i += 1
        elif c in "&|":
            end_command()
            if c == "|" and pipes is not None and cmd[i + 1:i + 2] != "|":
                pipes.append(len(commands))
            i += 1
            while i < n and cmd[i] in "&|":
                i += 1
        else:
            if c in "<>" and not quoted and re.fullmatch(r"\d?|\*", "".join(buf)):
                redirect = True
            buf.append(c)
            has = True
            i += 1
    end_command()
    return commands, subs


def _inner_script(tokens: list[str]):
    """If tokens is a shell wrapper with a script argument, return the script."""
    t = strip_prefix(tokens)
    if not t:
        return None
    prog = program_name(t[0])
    args = t[1:]
    if prog in _BASH_LIKE:
        for k, a in enumerate(args):
            if re.fullmatch(r"-[a-z]*c[a-z]*", a) and k + 1 < len(args):
                return " ".join(args[k + 1:])
    elif prog in _PWSH:
        for k, a in enumerate(args):
            if a.startswith("-") and len(a) > 1 and "command".startswith(a[1:].lower()):
                return " ".join(args[k + 1:])
    elif prog == "cmd":
        for k, a in enumerate(args):
            if a.lower() in ("/c", "/k", "/r"):
                return " ".join(args[k + 1:])
    elif prog in _EVAL:
        rest = [a for a in args if not (prog != "eval" and a.lower() == "-command")]
        return " ".join(rest) if rest else None
    return None


def split_commands(cmd: str, lenient: bool = False, _depth: int = 0) -> list[list[str]]:
    """One token list per simple command. Wrappers (bash -c, pwsh -Command,
    cmd /c, eval, iex) are replaced by the commands inside them. Heredoc bodies
    are dropped unless the heredoc feeds a shell. Text in $( ) is split out as
    extra commands. Raises ValueError on bad quoting unless lenient."""
    if _depth > MAX_DEPTH:
        raise ValueError("wrappers nested too deep")
    text, extras = _preprocess(cmd)
    commands, subs = _tokenize(text, lenient)
    out: list[list[str]] = []
    for tokens in commands:
        inner = _inner_script(tokens)
        if inner is not None:
            out.extend(split_commands(inner, lenient, _depth + 1))
        else:
            out.append(tokens)
    for s in subs + extras:
        out.extend(split_commands(s, lenient, _depth + 1))
    return out


def split_pipes(cmd: str, lenient: bool = False, _depth: int = 0) -> list[tuple[list[str], list[str]]]:
    """One (left tokens, right tokens) pair for each single | between commands,
    in the same text split_commands reads. Wrappers and $( ) text are searched
    too. A | inside quotes or a heredoc body is not a pipe."""
    if _depth > MAX_DEPTH:
        raise ValueError("wrappers nested too deep")
    text, extras = _preprocess(cmd)
    pipes: list[int] = []
    commands, subs = _tokenize(text, lenient, pipes)
    out: list[tuple[list[str], list[str]]] = []
    for idx in pipes:
        if 0 < idx < len(commands):
            out.append((commands[idx - 1], commands[idx]))
    for tokens in commands:
        inner = _inner_script(tokens)
        if inner is not None:
            out.extend(split_pipes(inner, lenient, _depth + 1))
    for s in subs + extras:
        out.extend(split_pipes(s, lenient, _depth + 1))
    return out


def split_pipe_chains(cmd: str, lenient: bool = False, _depth: int = 0) -> list[list[list[str]]]:
    """One list of commands for each run of consecutive single | in the same text
    split_pipes reads: `a | b | c` is one chain [a, b, c]. Wrappers and $( ) text are
    searched too."""
    if _depth > MAX_DEPTH:
        raise ValueError("wrappers nested too deep")
    text, extras = _preprocess(cmd)
    pipes: list[int] = []
    commands, subs = _tokenize(text, lenient, pipes)
    out: list[list[list[str]]] = []
    run: list[int] = []
    for idx in sorted(set(i for i in pipes if 0 < i < len(commands))) + [None]:
        if run and (idx is None or idx != run[-1] + 1):
            out.append(commands[run[0] - 1:run[-1] + 1])
            run = []
        if idx is not None:
            run.append(idx)
    for tokens in commands:
        inner = _inner_script(tokens)
        if inner is not None:
            out.extend(split_pipe_chains(inner, lenient, _depth + 1))
    for s in subs + extras:
        out.extend(split_pipe_chains(s, lenient, _depth + 1))
    return out
