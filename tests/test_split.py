"""split_commands: separators, wrappers, quoting, continuations, heredocs."""
import pytest

from oplib_hook import split_commands


@pytest.mark.parametrize("cmd,expected", [
    ("git status", [["git", "status"]]),
    ("cd a && git push", [["cd", "a"], ["git", "push"]]),
    ("a || b", [["a"], ["b"]]),
    ("a; b", [["a"], ["b"]]),
    ("a | b", [["a"], ["b"]]),
    ("a\nb", [["a"], ["b"]]),
    ("a\r\nb", [["a"], ["b"]]),
    ('echo "a && b"', [["echo", "a && b"]]),
    ("echo 'a ; b'", [["echo", "a ; b"]]),
    ('bash -c "git push"', [["git", "push"]]),
    ("bash -c 'git commit -m x'", [["git", "commit", "-m", "x"]]),
    ("sh -c 'cd a && git push'", [["cd", "a"], ["git", "push"]]),
    ('pwsh -c "git push"', [["git", "push"]]),
    ('pwsh -NoProfile -Command "git push"', [["git", "push"]]),
    ('powershell -Command "git push; git status"', [["git", "push"], ["git", "status"]]),
    ("cmd /c git push", [["git", "push"]]),
    ('cmd.exe /C "git push && echo hi"', [["git", "push"], ["echo", "hi"]]),
    ('bash -c "bash -c \\"git push\\""', [["git", "push"]]),
    ('echo "$(git commit -m x)"', [["echo", "$(git commit -m x)"], ["git", "commit", "-m", "x"]]),
    (r"C:\tools\git.exe status", [[r"C:\tools\git.exe", "status"]]),
    ('git commit -m ""', [["git", "commit", "-m", ""]]),
    # line continuations
    ("git \\\ncommit -m x", [["git", "commit", "-m", "x"]]),
    ("git `\ncommit -m x", [["git", "commit", "-m", "x"]]),
    ("git \\\r\ncommit -m x", [["git", "commit", "-m", "x"]]),
    # braces
    ("{ git push; }", [["git", "push"]]),
    ("{git commit -m x}", [["git", "commit", "-m", "x"]]),
    ("1 | % { git push }", [["1"], ["%"], ["git", "push"]]),
    ("git ${x} commit", [["git", "${x}", "commit"]]),
    ("git log @{u}", [["git", "log", "@{u}"]]),
    # keywords stay as words (git_tiers strips them as prefix words)
    ("if true; then git push; fi", [["if", "true"], ["then", "git", "push"], ["fi"]]),
    # eval-like wrappers
    ('eval "git push"', [["git", "push"]]),
    ("iex 'git push'", [["git", "push"]]),
    ("Invoke-Expression 'git push'", [["git", "push"]]),
    # single quotes hide $( )
    ("echo '$(git commit)'", [["echo", "$(git commit)"]]),
    # heredocs: body is data unless the heredoc feeds a shell
    ("cat <<'EOF'\ngit commit later\nEOF", [["cat", "<<EOF"]]),
    ("cat <<EOF\nthe git step isn't here\nEOF\nls", [["cat", "<<EOF"], ["ls"]]),
    ("bash <<'EOF'\ngit push\nEOF", [["bash", "<<EOF"], ["git", "push"]]),
    ("cat <<EOF | bash\ngit push\nEOF", [["cat", "<<EOF"], ["bash"], ["git", "push"]]),
    ('echo "a <<EOF"\ngit push', [["echo", "a <<EOF"], ["git", "push"]]),
    ("cat <<-EOF\n\tgit push\n\tEOF\nls", [["cat", "<<-EOF"], ["ls"]]),
    ("cat <<EOF\n$(git push)\nEOF", [["cat", "<<EOF"], ["git", "push"]]),
    # comments and arrays
    ("git status # it's fine\ngit commit", [["git", "status"], ["git", "commit"]]),
    ("echo a#b", [["echo", "a#b"]]),
    ('Start-Process git -ArgumentList @("commit","-m","x")',
     [["Start-Process", "git", "-ArgumentList", "commit,-m,x"]]),
    ("git.cmd push", [["git.cmd", "push"]]),
    # PowerShell here-strings
    ("$x = @'\ngit push\n'@\nls", [["$x", "=", ""], ["ls"]]),
])
def test_split(cmd, expected):
    assert split_commands(cmd) == expected


def test_unbalanced_quote_raises():
    with pytest.raises(ValueError):
        split_commands('git commit -m "oops')


def test_lenient_unbalanced_quote_runs_to_end():
    assert split_commands("echo don't use git", lenient=True) == [["echo", "dont use git"]]
    assert split_commands('git commit -m "oops', lenient=True) == [["git", "commit", "-m", "oops"]]
