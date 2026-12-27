"""working_note.py: each agent gets its own note, and learns no other path."""
import json
import os
import subprocess
import sys

import pytest

from conftest import ROOT

SCRIPT = ROOT / "scripts" / "working_note.py"


@pytest.fixture
def herdr(tmp_path, monkeypatch):
    """A made-up Herdr home, and a repo in a folder with a space."""
    home, repo, tools = tmp_path / "home", tmp_path / "tea shop", tmp_path / "tools"
    (home / "working-note").mkdir(parents=True)
    repo.mkdir()
    tools.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)

    class H:
        state = home / "working-note" / "state.json"

        def write(self, sessions, **more):
            self.state.write_text(json.dumps({"version": 1, "projects": {}, "sessions": sessions, **more}), encoding="utf-8")

        def read(self):
            return json.loads(self.state.read_text(encoding="utf-8"))

        def run(self, *args, terminal="t1", cwd=repo):
            # No `hc` on PATH: every session then counts as live.
            env = {k: v for k, v in os.environ.items() if k not in ("HC_TERMINAL_ID", "HERDR_APP_HOME")}
            git = os.path.dirname(subprocess.run([sys.executable, "-c", "import shutil; print(shutil.which('git'))"], capture_output=True, text=True).stdout.strip())
            env.update(HERDR_APP_HOME=str(home), PATH=git)
            if terminal:
                env["HC_TERMINAL_ID"] = terminal
            return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8")

    h = H()
    h.repo, h.docs, h.home = repo, repo / "docs", home
    return h


def test_make_uses_docs_and_tells_the_panel(herdr):
    herdr.write({}, widths={"p1": {"px": 500}})
    r = herdr.run("make")
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip().endswith("tea shop/docs/working-notes.md")
    assert (herdr.docs / "working-notes.md").read_bytes() == b""
    data = herdr.read()
    assert data["sessions"]["t1"]["note"] == r.stdout.strip()
    assert data["sessions"]["t1"]["project"].endswith("/tea shop")
    assert data["widths"] == {"p1": {"px": 500}}
    assert [p.name for p in herdr.state.parent.iterdir()] == ["state.json"]


def test_make_keeps_the_text_of_a_file_that_is_there(herdr):
    herdr.docs.mkdir()
    (herdr.docs / "working-notes.md").write_text("- [ ] Check the kettle\n")
    assert herdr.run("make").returncode == 0
    assert (herdr.docs / "working-notes.md").read_text() == "- [ ] Check the kettle\n"


def test_make_does_not_replace_the_note_that_the_operator_picked(herdr):
    herdr.write({"t1": {"note": "C:/n/Tea.md"}})
    assert herdr.run("make").stdout.strip() == "C:/n/Tea.md"
    assert not herdr.docs.exists()


def test_two_agents_get_two_files(herdr):
    names = [herdr.run("make", *more, terminal=t).stdout.strip().rsplit("/", 1)[1]
             for t, more in (("t1", []), ("t2", ["--name", "Menu: Icons!"]), ("t3", []), ("t4", ["--name", "menu icons"]))]
    assert names == ["working-notes.md", "working-notes-menu-icons.md", "working-notes-2.md", "working-notes-menu-icons-2.md"]


def test_a_worktree_uses_the_docs_of_the_main_folder(herdr, tmp_path):
    fixture = ["git", "-C", str(herdr.repo), "-c", "user.name=fixture", "-c", "user.email=fixture@localhost", "-c", "commit.gpgsign=false"]
    subprocess.run([*fixture, "commit", "-q", "--allow-empty", "-m", "x"], check=True)
    subprocess.run([*fixture, "worktree", "add", "-q", str(tmp_path / "tree")], check=True, capture_output=True)
    assert herdr.run("make", cwd=tmp_path / "tree").stdout.strip().endswith("tea shop/docs/working-notes.md")


def test_path_gives_only_the_own_note(herdr):
    herdr.write({"t2": {"note": "C:/n/Private.md"}})
    r = herdr.run("path")
    assert (r.returncode, r.stdout) == (3, "")
    assert "Private" not in r.stderr
    assert herdr.run("path", terminal="t2").stdout.strip() == "C:/n/Private.md"


def test_nothing_happens_outside_herdr_or_without_the_panel(herdr):
    assert herdr.run("make", terminal=None).returncode == 4
    herdr.state.parent.rmdir()
    assert herdr.run("make").returncode == 4
    assert not herdr.docs.exists()


def test_a_broken_state_file_is_not_changed(herdr):
    herdr.state.write_text("{ oops")
    assert herdr.run("make").returncode == 1
    assert herdr.state.read_text() == "{ oops"


def test_the_note_of_a_closed_agent_can_be_used_again(monkeypatch, tmp_path):
    import working_note as wn
    (tmp_path / "working-note").mkdir()
    old = tmp_path / "docs" / "working-notes.md"
    (tmp_path / "working-note" / "state.json").write_text(json.dumps({"sessions": {"gone": {"note": str(old)}}}))
    monkeypatch.setenv("HERDR_APP_HOME", str(tmp_path))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(wn, "_repo", lambda cwd: tmp_path)
    monkeypatch.setattr(wn, "_live", lambda: {"t1"})
    assert wn.make("t1", None).endswith("/docs/working-notes.md")
