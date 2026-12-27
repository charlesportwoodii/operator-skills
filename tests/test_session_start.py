"""hooks/session-start: the line about the working note shows only where there is a panel."""
import json
import os
import shutil
import subprocess

import pytest

from conftest import ROOT

GIT_BASH = r"C:\Program Files\Git\bin\bash.exe"
BASH = GIT_BASH if os.path.exists(GIT_BASH) else shutil.which("bash")


def context(home, terminal):
    env = {k: v for k, v in os.environ.items() if k not in ("HC_TERMINAL_ID", "CURSOR_PLUGIN_ROOT", "COPILOT_CLI", "MUSE_PLUGIN_ROOT")}
    env.update(CLAUDE_PLUGIN_ROOT=str(ROOT), HERDR_APP_HOME=str(home))
    if terminal:
        env["HC_TERMINAL_ID"] = terminal
    r = subprocess.run([BASH, str(ROOT / "hooks" / "session-start")], input='{"session_id": "abc-1"}', env=env,
                       capture_output=True, text=True, encoding="utf-8")
    assert (r.returncode, r.stderr) == (0, "")
    return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]


@pytest.mark.parametrize("terminal, panel, shown", [("t1", True, True), ("t1", False, False), (None, True, False)])
def test_working_note_line(tmp_path, terminal, panel, shown):
    if panel:
        (tmp_path / "working-note").mkdir()
    text = context(tmp_path, terminal)
    assert ("sidekick:working-note" in text) == shown
    # Hooks and skills look for this on a line of its own.
    assert "Sidekick session id: abc-1" in text.splitlines()
