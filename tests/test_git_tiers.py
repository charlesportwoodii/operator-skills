"""Git identity tiers (spec 7.2 layer 3). Table of command -> hook decision.

deny = a never-tier command, ask = an ask-tier command, None = no output.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import pretool_shell
from oplib_hook import split_commands
from checks.git_tiers import classify

ROOT = Path(__file__).resolve().parent.parent
ENTRY = ROOT / "hooks" / "pretool_shell.py"

D, A, N = "deny", "ask", None

TABLE = [
    # --- never: plain
    ("git commit -m x", D),
    ("git commit --amend", D),
    ("git commit-tree abc", D),
    ("git push", D),
    ("git push origin main", D),
    ("git tag v1", D),
    ("git tag -d v1", D),
    ("git notes add -m x", D),
    ("git notes copy a b", D),
    ("git notes merge x", D),
    ("git notes remove", D),
    ("git am patch.mbox", D),
    ("git merge main", D),
    ("git revert HEAD", D),
    ("git cherry-pick abc", D),
    ("git cherry-pick --continue", D),
    ("git pull", D),
    ("gh issue comment 3 -b x", D),
    ("gh discussion comment 3 -b x", D),
    ("gh pr close 3 --comment x", D),
    ("gh issue close 3 -c x", D),
    ("gh api -X POST repos/o/r/issues/3/comments -f body=x", D),
    ("gh api --method PATCH repos/o/r/pulls/3/reviews/1", D),
    ("gh api repos/o/r/issues/3/comments -f body=x", D),
    ("gh api graphql -f query='mutation{addComment(input:{}){clientMutationId}}'", D),
    ("gh api graphql -f query='mutation { addPullRequestReview(input:{}) { id } }'", D),
    # --- never: Review focus item 1 (chained or wrapped)
    ("git -C x commit", D),
    ("git -c user.name=x commit", D),
    ("git --git-dir=x/.git --work-tree=x commit -m y", D),
    ("cd a && git push", D),
    ('pwsh -c "git push"', D),
    ("bash -c 'git commit'", D),
    ("cmd /c git push", D),
    ("git status\ngit push", D),
    ("git status; git commit -m x", D),
    ("FOO=1 git push", D),
    ("git.exe push", D),
    ('& "C:\\Program Files\\Git\\cmd\\git.exe" push', D),
    ('echo "$(git commit -m x)"', D),
    # --- review probes: B1 line continuation
    ("git \\\ncommit -m x", D),
    ("git `\ncommit -m x", D),
    # --- B2 keywords and blocks
    ("if true; then git commit -m x; fi", D),
    ("for i in 1; do git push; done", D),
    ("while true; do git push; done", D),
    ("! git commit -m x", D),
    ("{ git push; }", D),
    ("& { git commit -m x }", D),
    ("{git commit -m x}", D),
    ("if ($true) { git commit -m x }", D),
    ("1 | % { git push }", D),
    ("try { git push } catch {}", D),
    # --- B3 wrappers
    ('eval "git commit -m x"', D),
    ("eval git commit -m x", D),
    ('Invoke-Expression "git commit -m x"', D),
    ("iex 'git commit -m x'", D),
    ('Start-Process git -ArgumentList "commit -m x"', D),
    ("Start-Process git commit", D),
    ("xargs git commit", D),
    ("echo x | xargs git commit", D),
    ("find . -exec git commit -m x ;", D),
    ("timeout 5 git push", D),
    ("nice git push", D),
    ("wsl git push", D),
    ("wsl -e git push", D),
    ("cmd /c start git push", D),
    ("git submodule foreach git commit -m x", D),
    ("git submodule foreach 'git push'", D),
    ("git bisect run git commit -m x", D),
    # --- B4 gh flag before the verb
    ("gh pr -R o/r comment 3 -b hi", A),
    ("gh pr --repo o/r review 3 --approve", A),
    ("gh issue -R o/r comment 3 -b hi", D),
    # --- S2 more git commands that write
    ("git update-ref refs/tags/v1 HEAD", D),
    ("git update-ref refs/heads/x HEAD", D),
    ("git mktag", D),
    ("git send-pack origin", D),
    ("git fast-import", D),
    ("git svn dcommit", D),
    ("git subtree push --prefix=x origin main", D),
    ("git --attr-source HEAD commit -m x", D),
    # --- m1 backslash escape
    ("git co\\mmit -m x", D),
    ("git comm\\it", D),
    # --- held bypasses from the review
    ("& git commit", D),
    ("& 'git' commit", D),
    ("/usr/bin/git commit", D),
    ('git "commit"', D),
    ("g'i't com\"\"mit", D),
    ("\\git commit", D),
    ("Git.EXE commit", D),
    ("git --paginate commit", D),
    ("git -P push", D),
    ("git -Cdir commit", D),
    ("git -ccore.x=1 commit", D),
    ('git -C "C:/My Repo" commit', D),
    # --- parse failure: lenient parse still gives never
    ('git commit -m "oops', D),
    ('gh pr comment 1 -b "oops', D),
    # --- allowed since 2026-12-05: a checkpoint covers the working tree, the reflog
    # covers commits (spec 7.2)
    ("git rebase main", N),
    ("git rebase --continue", N),
    ("git merge --ff-only main", N),
    ("git merge --no-commit x", N),
    ("git cherry-pick --no-commit abc", N),
    ("git cherry-pick -n abc", N),
    ("git revert --no-commit HEAD", N),
    ("git pull --ff-only", N),
    ("git reset --hard", N),
    ("git reset --soft HEAD~1", N),
    ("git checkout main", N),
    ("git checkout -b new", N),
    ("git checkout -- a.txt", N),
    ("git switch other", N),
    ("git switch -c new", N),
    ("git branch -D old", N),
    ("git branch newname", N),
    ("git branch -m a b", N),
    ("git stash", N),
    ("git stash pop", N),
    ("git stash drop", N),
    ("git worktree add ../w", N),
    ("git worktree remove --force ../w", N),
    ("git restore a.txt", N),
    ("git restore --staged a.txt", N),
    ("git clean -fd", N),
    ("git clean -n", N),
    ("git clean -nx", N),
    ("git clean --dry-run -X", N),
    ("git filter-branch --all", N),
    ("git replace a b", N),
    # --- ask: clean of ignored files (no checkpoint holds them)
    ("git clean -fdx", A),
    ("git clean -f -X", A),
    ("git clean -xf", A),
    # --- ask
    ("git filter-repo --force", A),
    ("git svn fetch", A),
    ("git subtree pull --prefix=x origin main", A),
    ("gh pr create --fill", A),
    # a PR comment, a PR review and a thread reply can be approved; issue comments and
    # other comments through gh api cannot
    ("gh pr comment 3 -b x", A),
    ("gh pr comment 3 --attach './shot.png#The new page'", A),
    ("gh pr comment 3 --delete-last --yes", A),
    ("gh pr comment 3 -b --help", A),
    ("gh pr comment 3 -b x && git push", D),
    ("gh pr review 3 --approve", A),
    ("gh pr review 3 --comment -b x --attach ./shot.png", A),
    ("gh pr review 3 -c -b x && git push", D),
    ("gh pr review --help", N),
    ("gh api repos/o/r/pulls/3/comments/55/replies -f body=x", A),
    ("gh api -X POST '/repos/{owner}/{repo}/pulls/3/comments/55/replies' -f body=x", A),
    ("gh api repos/o/r/pulls/3/comments/55/replies", N),
    ("gh api repos/o/r/pulls/3/comments -f body=x", D),
    ("gh api repos/o/r/pulls/3/reviews -f body=x", D),
    ("gh api -X PATCH repos/o/r/pulls/comments/55 -f body=x", D),
    ("gh api repos/o/r/issues/3/comments?x=/pulls/3/comments/55/replies -f body=x", D),
    ("gh api repos/o/r/pulls/3/comments/55/replies/../../../reviews -f body=x", D),
    ("gh pr comment --help", N),
    ("gh pr comment -h", N),
    ("gh pr comment --help > out.txt", N),
    ("gh pr merge 3", A),
    ("gh pr edit 3 --body x", A),
    ("gh pr close 3", A),
    ("gh issue create -t x", A),
    ("gh issue close 3", A),
    ("gh issue edit 3 --title y", A),
    ("gh release create v1", A),
    ("gh workflow run build.yml", A),
    ("gh release new v1", A),
    ("gh release edit v1 --draft=false", A),
    ("gh release delete v1 --yes", A),
    ("gh release delete-asset v1 a.zip", A),
    ("gh release upload v1 a.zip", A),
    ("gh api -X POST repos/o/r/releases", A),
    ("gh api -X DELETE repos/o/r/releases/5", A),
    ("gh api repos/o/r/actions/workflows/r.yml/dispatches -f ref=main", A),
    ("gh api repos/o/r/dispatches -f event_type=x", A),
    ("gh api -X PATCH repos/o/releases", N),
    ("gh api 'repos/o/r/dispatches?x=1' -f event_type=x", A),
    ("gh api repos/o/r/dispatches/ -f event_type=x", A),
    ("gh api -X POST repositories/1/releases", A),
    ("gh api -X POST repos/o/r/issues/3/comments?x=/repos/a/b/releases", D),
    ("gh api -X POST repos/o/r/releases/../issues/3/comments", D),
    # --- a split at >& or >| still finds the next command
    ("ls 2>&1 && git push", D),
    ("ls 2>&1&git push", D),
    ("ls 2>&1|git push", D),
    ("echo x \\>|git push", D),
    ("ls >&2; git push", D),
    # an escaped > is text, so the next command runs
    ("echo x `>|git push", D),
    ("echo x `>&git push", D),
    ('cmd /c "echo x ^>&git push"', D),
    ('cmd /c "echo x ^>|git push"', D),
    ("gh api -X DELETE repos/o/my-issues/releases/5", A),
    ("gh api -X POST repos/o/code-reviews/releases", A),
    ("gh api -X POST repos/o/code-reviews/issues/3/comments -f body=x", D),
    ("gh api -X DELETE repos/o/r/issues/comments/5", A),
    ("gh api graphql -f query='mutation { closeIssue(input:{}) { clientMutationId } }'", A),
    ("git -C x clean -fdx", A),
    ("gh -R o/r pr merge 3", A),
    # --- S1 aliases and external commands
    ("git -c alias.c=commit c", A),
    ("GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=alias.c GIT_CONFIG_VALUE_0=commit git c", A),
    ("GIT_CONFIG_COUNT=1 git status", A),
    ("GIT_CONFIG_PARAMETERS='alias.c=commit' git status", A),
    ("git ci -m x", A),
    # --- allow
    ("git status", N),
    ("git diff HEAD", N),
    ("git diff -c", N),
    ("git log --grep commit", N),
    ('git log --grep "git commit"', N),
    ('git log -S "a; git commit"', N),
    ("git log --format=%h(%s)", N),
    ('git log --author="Name <a@b.c>"', N),
    ("git log --oneline | sort", N),
    ("git show HEAD", N),
    ("git show HEAD:path/commit.txt", N),
    ("git blame a.txt", N),
    ("git fetch", N),
    ("git add -A", N),
    ("git merge-base a b", N),
    ("git commit-graph write", N),
    ("git notes list", N),
    ("git branch", N),
    ("git branch --list", N),
    ("git branch -a", N),
    ("git branch -vv", N),
    ("git branch --show-current", N),
    ("git remote -v", N),
    ("git rev-parse HEAD", N),
    ("git ls-files", N),
    ("git reflog", N),
    ("git cat-file -p HEAD", N),
    ("git for-each-ref refs/tags", N),
    ("git tag", N),
    ("git tag -l", N),
    ("git tag --list", N),
    ("git tag --contains HEAD", N),
    ("git tag --points-at HEAD", N),
    ("git tag -n", N),
    ("git merge --abort", N),
    ("git cherry-pick --abort", N),
    ("git rebase --abort", N),
    ("git stash list", N),
    ("git stash show", N),
    ("git --no-pager log", N),
    ("git -C x status", N),
    ('git -C "C:/My Repo" status', N),
    ("git worktree list", N),
    ("git submodule status", N),
    ("git submodule foreach git status", N),
    ("gh pr view 3", N),
    ("gh pr list", N),
    ("gh pr -R o/r view 3", N),
    ("gh api repos/o/r/issues/3/comments", N),
    ("gh api -X GET repos/o/r/issues/3/comments", N),
    ("gh api -X POST repos/o/r/labels", N),
    ("gh api graphql -f query='{viewer{login}}'", N),
    # --- not git or gh, text only
    ('echo "git commit"', N),
    ("echo git commit", N),
    ("echo 'git push'", N),
    ("echo '$(git commit)'", N),
    ("grep '$(git push)' file.txt", N),
    ('grep -r "git push" .', N),
    ("cat docs/commit.md", N),
    ("cat docs/git-commit.md", N),
    ("./commit.sh", N),
    ("ls -la", N),
    ("git-lfs status", N),
    ("echo don't use git", N),
    # --- heredoc bodies are data
    ("cat > n.md <<'EOF'\ngit commit later\nEOF", N),
    ("cat <<'EOF'\nthe git step isn't here\nEOF", N),
    ("cat <<EOF\ngit push\nEOF", N),
    ("$x = @'\ngit commit later\n'@\nWrite-Output $x", N),
    # --- heredoc into a shell is code
    ("bash <<'EOF'\ngit commit -m x\nEOF", D),
    ("cat <<EOF | bash\ngit push\nEOF", D),
    ("cat <<EOF\n$(git push)\nEOF", D),
    ('echo "x <<EOF"\ngit push', D),
    # --- round 2: R1 comments
    ("git status # it's fine\ngit commit -m x", D),
    ("git log # don't\ngit push", D),
    ("ls # don't forget\ngit push", D),
    ("git status # it's fine", N),
    ("echo a#b", N),
    ("git status # git commit", N),
    # --- R5 PowerShell arrays
    ('Start-Process git -ArgumentList @("commit","-m","x")', D),
    ('Start-Process -FilePath git -ArgumentList "commit","-m","x"', D),
    ('Start-Process git -ArgumentList @("status")', N),
    # --- R6 generic scan narrowed: harmless text in arguments
    ('cargo run -- --msg "git commit"', N),
    ('npm run build -- --message "fix git commit bug"', N),
    ('npm test -- -t "git push handler"', N),
    ('python -m pytest tests/test_git_tiers.py -k "git commit"', N),
    ('python script.py "git push failed"', N),
    ('curl -s -d "git commit" http://x', N),
    ('Get-ChildItem | Where-Object { $_.Name -match "git push" }', N),
    ("man git commit", N),
    ('cd "C:/My Repo/git commit stuff"', N),
    ("sed -n '/git commit/p' notes.md", N),
    ("sed -i 's/git commit/x/' notes.md", N),
    ("awk '/git push/' notes.md", N),
    ("git log --oneline | sed 's/git push/x/'", N),
    ("which git gh", N),
    ("scoop install git gh", N),
    ("apt install git curl", N),
    ('Set-Content notes.md "git commit later"', N),
    ('Add-Content n.md "git push"', N),
    ('"x" | Out-File a.txt', N),
    ("echo x | tee git-push.txt", N),
    ("python -c \"import os; os.system('git commit -m x')\"", N),
    ("node -e \"require('child_process').execSync('git push')\"", N),
    # --- R6 runners still read
    ('wsl bash -c "git push"', D),
    ("sudo -u x git push", D),
    ("env -i git push", D),
    ("time -p git push", D),
    ("find . -name x -exec git push ;", D),
    ('find . -name "git push"', N),
    # --- R7 lfs, flow, absorb
    ("git lfs push origin main", D),
    ("git lfs ls-files", N),
    ("git lfs status", N),
    ("git flow feature finish x", D),
    ("git flow release publish v1", D),
    ("git flow feature list", N),
    ("git absorb", A),
    # --- R8 gh api and alias, R10 .cmd, gist
    ("gh api repos/o/r/pulls/3/merge -X PUT", A),
    ("gh api repos/o/r/pulls/3/merge -f merge_method=squash", A),
    ("gh api repos/o/r/issues -f title=x -X POST", A),
    ("gh api repos/o/r/issues -f title=x", A),
    ("gh api repos/o/r/issues/3/comments -f body=x", D),
    ("gh api graphql -F query=@m.graphql", A),
    ("gh alias set x 'pr comment'", A),
    ("gh gist create a.txt", A),
    ("git.cmd push", D),
    ("gh.cmd pr comment 3 -b x", A),
    ("C:\\x\\git.bat push", D),
    # --- parse failure with lenient result allow
    ('echo "oops', N),
    ('git log --grep "oops', N),
]


@pytest.fixture(autouse=True)
def _isolated_state(state_root):
    """Parse-failure paths write to hooklog; keep that out of the real state root."""


@pytest.mark.parametrize("cmd,expected", TABLE)
def test_decide(cmd, expected):
    assert pretool_shell.decide(cmd)[0] == expected


TAG_READS = [
    "git tag --sort=-creatordate",
    "git tag --sort -v:refname",
    "git tag --format='%(refname)'",
    "git tag --merged master",
    "git tag --no-contains HEAD",
    "git tag -l 'v1*' --sort=refname",
    "git tag -n5",
    "git tag -v v1",
    "git tag -h",
    "git tag > tags.txt",
    "git tag > tags.txt 2>&1",
    "git tag --sort=refname >> t.txt",
    "git -C x tag --sort=refname",
    "git tag >| tags.txt",
    "git tag &> tags.txt",
    "git tag --sort=refname&>tags.txt",
    "git tag --sort=refname 2>&1",
    "git tag 2>/dev/null",
    "git tag > 'my tags.txt'",
]

TAG_WRITES = [
    "git tag v1",
    "git tag -d v1",
    "git tag --del v1",
    "git tag -a v1 -m x",
    "git tag -am x v1",
    "git tag -f v1",
    "git tag --sort=refname v1",
    "git tag --sort refname v1",
    "git tag -- v1",
    "git tag v1 > out.txt",
    # a redirect in the middle does not hide the tag name
    "git tag 2>&1 v1",
    "git tag >&2 v1",
    "git tag > out.txt 2>&1 v1",
    "git tag --sort=refname 2>&1 v1",
    "git tag 2>&1 -d v1",
    "git tag >&2 -d v1",
    "git tag >| out.txt v1",
    "git tag &>/dev/null v1",
    "git tag --sort=refname &>/dev/null v1",
    "git tag --sort=refname &>x -d v1",
    "git tag --sort=refname &>>x v1",
    "git tag 2>&1 &>x v1",
    # quoted text is a name, not a redirect
    "git tag '>v1'",
    "git tag '2>x'",
    "git tag '2'>x",
]


@pytest.mark.parametrize("sep", [";", "; ", " & ", "&", "&&", " && ", "&&>x; ", "|", " | ", "||", "\n"])
@pytest.mark.parametrize("redirect", ["", ">f", "> f", ">>f", "2>&1", ">&2", ">f 2>&1", "&>f",
                                      "&>>f", ">|f", "<f", "2>/dev/null", "*>f"])
def test_redirect_never_hides_the_next_command(redirect, sep):
    assert pretool_shell.decide(f"git tag {redirect}{sep}git push")[0] == "deny"


@pytest.mark.parametrize("cmd", TAG_READS)
def test_tag_reads_pass(cmd):
    assert pretool_shell.decide(cmd)[0] is None


@pytest.mark.parametrize("cmd", TAG_WRITES)
def test_tag_writes_denied(cmd):
    assert pretool_shell.decide(cmd)[0] == "deny"


def test_deny_and_ask_reasons():
    kind, reason = pretool_shell.decide("git push")
    assert kind == "deny" and "theirs alone" in reason
    assert pretool_shell.decide("git svn fetch") == (
        "ask", "The operator must approve this git action: git svn fetch")
    assert pretool_shell.decide('git commit -m "oops') == (
        "deny", "hook could not parse; run it yourself")


def test_never_reason_names_the_part():
    kind, reason = pretool_shell.decide("git tag --sort=refname; git push")
    assert kind == "deny"
    assert "The blocked part is: git push." in reason and "theirs alone" in reason


def test_never_reason_cuts_long_text():
    kind, reason = pretool_shell.decide(f'git commit -m "{"x" * 500}"')
    assert kind == "deny"
    part = reason.split("The blocked part is: ")[1].split("...")[0]
    assert len(part) == 200 and part.startswith("git commit -m xxx")


@pytest.mark.parametrize("cmd", [
    'echo "git commit"', "ls -la", "git-lfs status", "echo don't use git",
    "cat <<'EOF'\ngit commit later\nEOF",
])
def test_classify_none_exactly(cmd):
    for tokens in split_commands(cmd, lenient=True):
        assert classify(tokens) is None


def test_classify_allow_is_allow():
    assert classify(["git", "status"]) == "allow"
    assert classify(["git", "push"]) == "never"
    assert classify(["git", "svn", "fetch"]) == "ask"


# --- the entry point as a subprocess, like a real hook ---

def run_hook(payload, state_root_dir, raw=None):
    env = dict(os.environ, LOCALAPPDATA=str(state_root_dir))
    data = raw if raw is not None else json.dumps(payload)
    p = subprocess.run([sys.executable, str(ENTRY)], input=data, capture_output=True,
                       text=True, env=env)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout) if p.stdout.strip() else None


def hook_for(cmd, tool="Bash"):
    return {"tool_name": tool, "tool_input": {"command": cmd}, "session_id": "s1"}


def decision(out):
    return out["hookSpecificOutput"]["permissionDecision"] if out else None


@pytest.mark.parametrize("tool", ["Bash", "PowerShell"])
def test_entry_never_denies(tool, tmp_path):
    out = run_hook(hook_for("cd a && git push", tool), tmp_path)
    h = out["hookSpecificOutput"]
    assert h["hookEventName"] == "PreToolUse"
    assert h["permissionDecision"] == "deny"
    assert "theirs alone" in h["permissionDecisionReason"]


def test_denied_api_comment_names_the_approved_way(tmp_path):
    out = run_hook(hook_for("gh api repos/o/r/issues/3/comments -f body=x"), tmp_path)
    assert decision(out) == "deny"
    reason = out["hookSpecificOutput"]["permissionDecisionReason"]
    assert "gh pr comment" in reason and "gh pr review" in reason and "/replies" in reason


def test_entry_ask(tmp_path):
    out = run_hook(hook_for("git svn fetch"), tmp_path)
    h = out["hookSpecificOutput"]
    assert h["permissionDecision"] == "ask"
    assert h["permissionDecisionReason"] == \
        "The operator must approve this git action: git svn fetch"


def test_entry_strictest_wins(tmp_path):
    out = run_hook(hook_for("git rebase main && git push"), tmp_path)
    assert decision(out) == "deny"


@pytest.mark.parametrize("cmd", [
    "git status", "ls", "git log --grep commit", 'echo "git commit"',
    "cat <<'EOF'\ngit commit later\nEOF",
])
def test_entry_allow_is_silent(cmd, tmp_path):
    assert run_hook(hook_for(cmd), tmp_path) is None


def test_entry_ignores_other_tools(tmp_path):
    payload = {"tool_name": "Read", "tool_input": {"file_path": "x"}}
    assert run_hook(payload, tmp_path) is None


# PowerShell syntax through the entry point
@pytest.mark.parametrize("cmd,expected", [
    ("& git commit -m x", "deny"),
    ('& "C:\\Program Files\\Git\\cmd\\git.exe" push', "deny"),
    ("if ($true) { git push }", "deny"),
    ('git status; if ($?) { git commit -m "x" }', "deny"),
    ('Start-Process git -ArgumentList "push"', "deny"),
    ("Invoke-Expression 'git push'", "deny"),
    ('git commit -m "a`"b"', "deny"),
    ("git status | Where-Object x", None),
    ('Write-Output "git push"', None),
    ("$x = @'\ngit push\n'@", None),
    ("git svn fetch", "ask"),
    ("git status # it's fine\ngit commit -m x", "deny"),
    ('Start-Process git -ArgumentList @("commit","-m","x")', "deny"),
])
def test_entry_powershell(cmd, expected, tmp_path):
    assert decision(run_hook(hook_for(cmd, "PowerShell"), tmp_path)) == expected


# --- parse failure (Review focus item 4) ---

def test_parse_failure(tmp_path):
    out = run_hook(hook_for('git commit -m "oops'), tmp_path)
    h = out["hookSpecificOutput"]
    assert h["permissionDecision"] == "deny"
    assert h["permissionDecisionReason"] == "hook could not parse; run it yourself"

    out = run_hook(hook_for('gh pr comment 1 -b "oops'), tmp_path)
    assert decision(out) == "deny"


def test_parse_failure_without_git_allows_and_logs(tmp_path):
    out = run_hook(hook_for('echo "oops'), tmp_path)
    assert out is None
    logs = list((tmp_path / "sidekick" / "hooklog").glob("*.log"))
    assert len(logs) == 1
    assert logs[0].read_text(encoding="utf-8").strip() != ""


def test_parse_failure_apostrophe_in_text_allows(tmp_path):
    assert run_hook(hook_for("echo don't use git"), tmp_path) is None


def test_malformed_json(tmp_path):
    out = run_hook(None, tmp_path, raw="{not json git push")
    assert decision(out) == "deny"
    assert run_hook(None, tmp_path, raw="{not json at all") is None
    assert len(list((tmp_path / "sidekick" / "hooklog").glob("*.log"))) == 1


# --- failure policy: checks crash, imports fail ---

def test_import_failure_denies_git_only(monkeypatch):
    import checks
    monkeypatch.delattr(checks, "git_tiers", raising=False)
    monkeypatch.setitem(sys.modules, "checks.git_tiers", None)
    assert pretool_shell.decide("git status")[0] == "deny"
    assert pretool_shell.decide("ls")[0] is None


def test_crash_keeps_earlier_decisions(monkeypatch):
    def first(commands, data):
        return "ask", "first"

    def boom(commands, data):
        raise RuntimeError("boom")

    monkeypatch.setattr(pretool_shell, "CHECKS", [first, boom])
    assert pretool_shell.decide("ls") == ("ask", "first")
    assert pretool_shell.decide("git status") == ("ask", "first")


def test_crash_in_git_check_denies_git(monkeypatch):
    def boom(commands, data):
        raise RuntimeError("boom")

    monkeypatch.setattr(pretool_shell, "CHECKS", [boom])
    monkeypatch.setattr(pretool_shell, "FAIL_CLOSED", {boom})
    assert pretool_shell.decide("git status")[0] == "deny"
    assert pretool_shell.decide("ls")[0] is None
