"""Git identity tiers (spec 7.2 layer 3).

classify(tokens) -> "never" | "ask" | "allow" | None
None means the command is not git or gh (and holds no git or gh inside it).

Known limits. This is a string-level check on the command text. It cannot see:
- variable expansion: `git $c`, `c=commit; git $c`, `$g='git'; & $g commit`
- scripts the model writes and then runs (`python x.py`, `./x.sh`)
- `pwsh -EncodedCommand` (base64 text is not decoded)
- aliases in the user's own git config (only unknown subcommands ask)
- `$env:GIT_CONFIG_COUNT=1` set on an earlier PowerShell line
- backtick command substitution inside double quotes
- `python -c "...git commit..."`, `node -e "..."`: code in other languages that runs git
- a heredoc marker inside a comment (`echo hi # <<EOF`): the body after it is read as data
- a PowerShell here-string fed to iex or pwsh (`@' ... '@ | iex`): the body is read as data
- a heredoc fed to a shell that is not the first word (`wsl bash <<EOF`, `source /dev/stdin
  <<EOF`, `eval "$(cat <<EOF ...)"`): the body is read as data
- brace expansion: `git {commit,status}`
- a git or gh word inside the arguments of a program that is not a known runner
  (xargs, find -exec, timeout, nice, nohup, env, sudo, time, wsl, start, cmd, Start-Process,
  watch, parallel): `cargo run -- "git commit"` is read as plain text
- a here-string fed to a shell: `bash <<< "git push"`
- text piped to a shell or iex: `echo "git push" | sh`, `'git push' | iex`
- a comment that ends in a backslash or a backtick: it joins the next line, which is hidden
- a PowerShell block comment before a command: `<# note #> git push`
- runners not on the list: npx, npm exec, stdbuf, setsid, winpty, `su -c`, `ssh host ...`, docker
- `cmd /c call git push`: the word `call` before git
- command names built by concatenation or `&`: `& ('g'+'it') push`, `& (Get-Command git) push`
"""
import re

from oplib_hook import Redirect, program_name, split_commands, strip_prefix_ex

_REASON_CUT = 200


def never_reason(tokens: list[str]) -> str:
    """Names the blocked command: in a long command line the rest may be harmless."""
    part = " ".join(" ".join(tokens).split())
    if len(part) > _REASON_CUT:
        part = part[:_REASON_CUT] + "..."
    return (f"Nothing in this command ran. The blocked part is: {part}. "
            "Commit, push, tag, and issue comments are theirs alone. "
            "If the operator asked in the chat for a post on a pull request, use gh pr comment "
            "or gh pr review (--attach adds an image), or for a reply in a review thread "
            "gh api repos/OWNER/REPO/pulls/N/comments/ID/replies -f body=TEXT. "
            "Otherwise put what they need in the hand-over.")


def ask_reason(tokens: list[str]) -> str:
    return "The operator must approve this git action: " + " ".join(tokens)


_ORDER = {None: 0, "allow": 1, "ask": 2, "never": 3}


def _max(a, b):
    return a if _ORDER[a] >= _ORDER[b] else b


# Options before the subcommand that take a value in the next token
# (from `git --help`). --exec-path takes a value only as --exec-path=P.
_GIT_VALUE_OPTS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace",
                   "--super-prefix", "--config-env", "--attr-source"}
_GH_VALUE_OPTS = {"-R", "--repo", "--hostname"}

# Built-in git commands (git help -a, plus contrib commands that ship with git).
# A subcommand not in this set is an alias or an external git-<name>: ask.
BUILTIN = frozenset("""
add am annotate apply archive backfill bisect blame branch bugreport bundle cat-file
check-attr check-ignore check-mailmap check-ref-format checkout checkout-index cherry
cherry-pick citool clean clone column commit commit-graph commit-tree config count-objects
credential credential-cache credential-store cvsexportcommit cvsimport cvsserver daemon
describe diagnose diff diff-files diff-index diff-tree difftool fast-export fast-import
fetch fetch-pack filter-branch fmt-merge-msg for-each-ref for-each-repo format-patch fsck
fsck-objects gc get-tar-commit-id grep gui hash-object help hook http-backend http-fetch
http-push imap-send index-pack init init-db instaweb interpret-trailers log ls-files
ls-remote ls-tree mailinfo mailsplit maintenance merge merge-base merge-file merge-index
merge-one-file merge-tree mergetool mktag mktree multi-pack-index mv name-rev notes p4
pack-objects pack-redundant pack-refs patch-id prune prune-packed pull push quiltimport
range-diff read-tree rebase receive-pack reflog refs remote repack replace replay
request-pull rerere reset restore rev-list rev-parse revert rm scalar send-email send-pack
shell shortlog show show-branch show-index show-ref sparse-checkout stage stash status
stripspace submodule subtree svn switch symbolic-ref tag unpack-file unpack-objects
update-index update-ref update-server-info upload-archive upload-pack var verify-commit
verify-pack verify-tag version web--browse whatchanged worktree write-tree archimport
""".split())

_NEVER_SUBS = {"commit", "commit-tree", "push", "am", "update-ref", "mktag", "send-pack",
               "fast-import"}

# Commands whose text arguments are data: git or gh inside them is not run.
DATA_COMMANDS = {"echo", "printf", "write-output", "write-host", "cat", "type", "get-content",
                 "grep", "rg", "select-string", "findstr", "sls", "set-content", "add-content",
                 "out-file", "tee"}

_GIT_WORDS = {"git", "gh"}


def _unesc(tok: str) -> str:
    """bash removes an unquoted backslash before a letter: co\\mmit is commit."""
    if isinstance(tok, Redirect):
        return tok
    return re.sub(r"\\(?=[A-Za-z])", "", tok)


def _skip_globals(args: list[str], value_opts: set[str]):
    """Return (rest, config_keys). Skips leading global options."""
    keys = []
    i = 0
    while i < len(args) and args[i].startswith("-"):
        a = args[i]
        if a in value_opts:
            if i + 1 < len(args):
                if a == "-c":
                    keys.append(args[i + 1].split("=", 1)[0].lower())
                elif a == "--config-env":
                    keys.append(args[i + 1].split("=", 1)[0].lower())
            i += 2
        else:
            if a.startswith("-c") and not a.startswith("--") and len(a) > 2:
                keys.append(a[2:].split("=", 1)[0].lower())
            elif a.startswith("--config-env="):
                keys.append(a[13:].split("=", 1)[0].lower())
            i += 1  # --opt=value, -p, --no-pager, ...
    return args[i:], keys


def _has(args, *names):
    return any(a in names for a in args)


def _short_has(args, letters):
    """True if a single-dash bundle such as -dD holds one of the letters."""
    for a in args:
        if re.fullmatch(r"-[A-Za-z]+", a) and any(ch in letters for ch in a[1:]):
            return True
    return False


def _classify_rest(rest: list[str]):
    """Strictest result for a command given as separate tokens or one string."""
    if len(rest) == 1 and re.search(r"\s", rest[0]):
        cmds = split_commands(rest[0], lenient=True)
    else:
        cmds = [rest]
    best = "allow"
    for c in cmds:
        best = _max(best, classify(c) or "allow")
    return best


_REDIRECT = re.compile(r"(?:\d|\*|&)?(?:>>|>\||>&|<&|>|<)(.*)", re.S)
# `git tag` options that make it list or verify, whatever else is on the line.
_TAG_LISTING = {"-l", "-n", "-v", "-h", "--list", "--contains", "--no-contains", "--merged",
                "--no-merged", "--points-at", "--verify", "--help"}
# Options that only shape a list: with a tag name and none of the above, git makes a tag.
_TAG_NEUTRAL = {"-i", "--sort", "--format", "--column", "--no-column", "--color", "--no-color",
                "--ignore-case", "--omit-empty"}


def _drop_redirects(args: list[str]) -> list[str]:
    """args without unquoted redirects: `> file`, `>>file`, `2>&1`, `*> file`, `< file`."""
    out, skip = [], False
    for a in args:
        if skip:
            skip = False
            continue
        m = _REDIRECT.fullmatch(a) if isinstance(a, Redirect) else None
        if m:
            skip = not m.group(1)  # the file name is the next token
        else:
            out.append(a)
    return out


def _tag_is_read_only(args: list[str]) -> bool:
    """True if `git tag <args>` only lists or verifies. An option that is not known to be
    read-only counts as a write: git also accepts shortened names such as --del."""
    listing = named = skip = False
    for a in _drop_redirects(args):
        if skip:
            skip = False
        elif a == "--":
            continue
        elif a.startswith("-"):
            opt = "-n" if re.fullmatch(r"-n\d+", a) else a.split("=", 1)[0]
            if opt in _TAG_LISTING:
                listing = True
            elif opt not in _TAG_NEUTRAL:
                return False
            skip = a in ("--sort", "--format")
        else:
            named = True
    return listing or not named


def _git(args: list[str]) -> str:
    rest, keys = _skip_globals(args, _GIT_VALUE_OPTS)
    if any(k.startswith("alias.") for k in keys):
        return "ask"  # an alias can hide any subcommand
    if not rest:
        return "allow"
    sub, a = rest[0], rest[1:]

    if sub in _NEVER_SUBS:
        return "never"
    if sub == "svn":
        return "never" if a and a[0] == "dcommit" else "ask"
    if sub == "subtree":
        return "never" if a and a[0] == "push" else "ask"
    if sub == "tag":
        return "allow" if _tag_is_read_only(a) else "never"
    if sub == "notes":
        return "never" if a and a[0] in ("add", "edit", "append", "copy", "merge", "remove") \
            else "allow"
    if sub == "merge":
        if "--abort" in a:
            return "allow"
        return "allow" if _has(a, "--ff-only", "--no-commit") else "never"
    if sub in ("revert", "cherry-pick"):
        if sub == "cherry-pick" and "--abort" in a:
            return "allow"
        return "allow" if _has(a, "--no-commit") or _short_has(a, "n") else "never"
    if sub == "pull":
        return "allow" if _has(a, "--ff-only") else "never"
    if sub == "clean":
        # Ignored files (.env, local config) are never in a checkpoint: nothing could bring
        # them back. A dry run only lists.
        dry = _has(a, "--dry-run") or _short_has(a, "n")
        return "ask" if _short_has(a, "xX") and not dry else "allow"
    if sub == "submodule" and "foreach" in a:
        cmd = [x for x in a[a.index("foreach") + 1:]]
        while cmd and cmd[0].startswith("-"):
            cmd = cmd[1:]
        return _max("allow", _classify_rest(cmd)) if cmd else "allow"
    if sub == "bisect" and a and a[0] == "run":
        return _classify_rest(a[1:]) if a[1:] else "allow"
    if sub == "lfs":
        return "never" if a and a[0] == "push" else "allow"
    if sub == "flow":
        return "never" if any(x in ("finish", "publish") for x in a[:2]) else "allow"
    if sub == "absorb":
        return "ask"
    if sub not in BUILTIN:
        return "ask"  # an alias or an external git-<name>
    return "allow"


_MUTATING = {"POST", "PATCH", "PUT"}
# Paths that change a release or start a workflow when they are written to.
_RELEASE_PATH = re.compile(
    r"(?:^|/)(?:repos/[^/]+/[^/]+|repositories/\d+)/"
    r"(?:releases(?:/|$)|(?:actions/workflows/[^/]+/)?dispatches/?$)")


_REPO_PREFIX = re.compile(
    r"(?:https?://[^/]+/(?:api/v3/)?|/)?(?:repos/[^/]+/[^/]+|repositories/\d+)/")

# A reply in an existing review thread: the one gh api comment the operator can approve.
_THREAD_REPLY = re.compile(r"pulls/\d+/comments/\d+/replies/?")


def _gh_api(a: list[str]) -> str:
    method = None
    has_fields = False
    has_input = False
    path = None
    i = 0
    while i < len(a):
        x = a[i]
        if x in ("-X", "--method") and i + 1 < len(a):
            method = a[i + 1].upper()
            i += 2
            continue
        if x.startswith("--method="):
            method = x.split("=", 1)[1].upper()
        elif x.startswith("-X") and len(x) > 2:
            method = x[2:].upper()
        elif x in ("-f", "-F", "--field", "--raw-field", "--input"):
            has_fields = True
            has_input = has_input or x == "--input"
            i += 2
            continue
        elif x.startswith(("-f", "-F", "--field=", "--raw-field=", "--input=")):
            has_fields = True
            has_input = has_input or x.startswith("--input=")
        elif x in ("-H", "--header", "-q", "--jq", "-t", "--template", "--hostname", "--cache"):
            i += 2
            continue
        elif not x.startswith("-") and path is None:
            path = x
        i += 1
    if path == "graphql":
        text = " ".join(a)
        if re.search(r"\bmutation\b", text, re.I):
            return "never" if re.search(r"comment|review", text, re.I) else "ask"
        # a query read from a file cannot be checked
        return "ask" if has_input or re.search(r"query=@", " ".join(a)) else "allow"
    if path is None:
        return "allow"
    # gh api sends POST when fields are given and no method is set
    mutating = (method in _MUTATING) or (method is None and has_fields)
    if re.search(r"/pulls/\d+/merge", path):
        return "ask" if mutating else "allow"
    full, path = path, _REPO_PREFIX.sub("", path, count=1) if _REPO_PREFIX.match(path) else path
    if not re.search(r"(comments|reviews|issues)", path):
        if _RELEASE_PATH.search(full.split("?", 1)[0]):
            return "ask" if mutating or method == "DELETE" else "allow"
        return "allow"
    if method == "DELETE":
        return "ask" if re.search(r"(comments|reviews)", path) else "allow"
    if not mutating:
        return "allow"
    if _THREAD_REPLY.fullmatch(path):
        return "ask"
    # any other comment or review here is never; creating or editing an issue asks
    return "never" if re.search(r"(comments|reviews)", path) else "ask"


def _comment_flag(a) -> bool:
    return any(x == "--comment" or x.startswith("--comment=") or x == "-c"
               or (x.startswith("-c") and not x.startswith("--") and len(x) > 2)
               for x in a)


def _gh(args: list[str]) -> str:
    rest, _ = _skip_globals(args, _GH_VALUE_OPTS)
    if not rest:
        return "allow"
    sub, a = rest[0], rest[1:]
    if sub == "api":
        return _gh_api(a)
    # find the verb past flags (and the values of -R / --repo / --hostname)
    verb, i = "", 0
    while i < len(a):
        if a[i] in _GH_VALUE_OPTS:
            i += 2
        elif a[i].startswith("-"):
            i += 1
        else:
            verb = a[i]
            break
    if sub in ("pr", "issue", "discussion"):
        if sub == "pr" and verb in ("comment", "review"):
            # the operator can approve these; their help posts nothing
            only_help = _drop_redirects(a[i + 1:]) in (["--help"], ["-h"])
            return "allow" if only_help else "ask"
        if verb in ("comment", "review"):
            return "never"
        if verb in ("close", "reopen") and _comment_flag(a):
            return "never"
        if verb in ("close", "edit", "create", "merge"):
            return "ask"
    if sub == "release" and verb in ("create", "new", "edit", "delete", "delete-asset", "upload"):
        return "ask"
    if sub == "gist" and verb == "create":
        return "ask"
    if sub == "alias" and verb == "set":
        return "ask"
    if sub == "workflow" and verb == "run":
        return "ask"
    return "allow"


_START_FLAGS = {"-argumentlist", "-wait", "-nonewwindow", "-passthru"}
_START_VALUE_FLAGS = {"-workingdirectory", "-windowstyle", "-verb"}


def _start_process_args(args: list[str]) -> list[str]:
    out, skip = [], False
    for a in args:
        if skip:
            skip = False
            continue
        low = a.lower()
        if low in _START_FLAGS:
            continue
        if low in _START_VALUE_FLAGS:
            skip = True
            continue
        for piece in a.split(","):
            if re.search(r"\s", piece):
                parts = split_commands(piece, lenient=True)
                out.extend(parts[0] if parts else [])
            elif piece:
                out.append(piece)
    return out


_RUNNERS = {"xargs", "timeout", "nice", "nohup", "env", "sudo", "time", "wsl", "start", "cmd",
            "start-process", "saps", "watch", "parallel", "command", "exec", "builtin"}
_SHELL_PROGS = {"bash", "sh", "zsh", "dash", "pwsh", "powershell", "cmd"}
_CMD_FLAGS = {"-c", "-command", "-lc", "-ic", "/c", "/k"}


def _find_exec_tail(t: list[str]) -> list[str]:
    """Tokens that find runs: everything after -exec / -execdir / -ok / -okdir."""
    for k, x in enumerate(t):
        if x in ("-exec", "-execdir", "-ok", "-okdir"):
            return t[k + 1:]
    return []


def classify(tokens: list[str], _depth: int = 0):
    if _depth > 6:
        return "ask"
    t, assigns = strip_prefix_ex(tokens)
    if not t:
        return None
    prog = program_name(t[0])
    if prog not in _GIT_WORDS:
        prog = program_name(_unesc(t[0]))
    if prog == "git":
        r = _git([_unesc(x) for x in t[1:]])
        if any(n.upper().startswith("GIT_CONFIG") for n in assigns):
            r = _max(r, "ask")
        return r
    if prog == "gh":
        return _gh([_unesc(x) for x in t[1:]])
    if prog in DATA_COMMANDS:
        return None

    best = None
    # Command text handed to a shell or to Start-Process: classify it.
    seen_shell = prog in _SHELL_PROGS
    for i in range(1, len(t)):
        tok = t[i]
        if program_name(tok) in _SHELL_PROGS:
            seen_shell = True
        if (t[i - 1].lower() in _CMD_FLAGS and seen_shell
                and re.search(r"\s", tok) and re.search(r"\b(git|gh)\b", tok)):
            for sub in split_commands(tok, lenient=True):
                best = _max(best, classify(sub, _depth + 1))

    # Runners execute their arguments: look for a git or gh word among them.
    payload = runner_payload(tokens, _GIT_WORDS)
    if payload:
        best = _max(best, classify(payload, _depth + 1))
    return best


def _runner_tail(tokens: list[str]):
    """(runner program name, the tokens the runner runs) or None if not a runner."""
    t, assigns = strip_prefix_ex(tokens)
    if not t:
        return None
    word_stripped = len(tokens) - len(t) > len(assigns)
    prog = program_name(t[0])
    if prog == "find":
        return prog, _find_exec_tail(t)
    if prog in _RUNNERS or (word_stripped and t[0].startswith("-")):
        return prog, t[1:]
    return prog, []


def _payload_from(prog: str, tail_list: list[str], i: int) -> list[str]:
    tail = tail_list[i:]
    if prog in ("start-process", "saps", "start"):
        tail = [tail[0]] + _start_process_args(tail[1:])
    return tail


def runner_payload(tokens: list[str], words: set[str]):
    """If tokens is a runner (xargs, timeout, find -exec, Start-Process, ...), return the
    tokens of the command it runs, starting at the first argument whose program name is in
    words. Return None when it is not a runner or no argument matches."""
    r = _runner_tail(tokens)
    if not r:
        return None
    prog, tail_list = r
    for i, tok in enumerate(tail_list):
        if program_name(_unesc(tok)) in words:
            return _payload_from(prog, tail_list, i)
    return None


_OPTION_VALUE = re.compile(r"\d+[smhd]?|\{\}")


def runner_first_command(tokens: list[str]):
    """The command a runner runs: its first word after the runner's own options and
    numbers (`timeout 5`, `xargs -n1`, `start /b`), with the rest of its tokens.
    None when tokens is not a runner or nothing follows the options."""
    r = _runner_tail(tokens)
    if not r:
        return None
    prog, tail_list = r
    for i, tok in enumerate(tail_list):
        if prog != "find" and (tok.startswith(("-", "/")) or _OPTION_VALUE.fullmatch(tok)):
            continue
        return _payload_from(prog, tail_list, i)
    return None
