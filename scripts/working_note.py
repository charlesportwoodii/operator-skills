"""Find or make the working note of the agent in this Herdr terminal.

  working_note path               print the path of this agent's note; exit 3 when it has none
  working_note make [--name X]    the same, but make a note when there is none

make uses <repo>/docs/working-notes.md. When another live agent has that file, it uses
docs/working-notes-<X>.md, or -2, -3 and so on. It records the note in the panel's
state.json, and the panel opens it. A note that this agent already has is never replaced.

It prints this agent's path only: the other notes in state.json are private.
Exit 1: something is wrong. Exit 3: no note. Exit 4: not in Herdr, or no panel.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path


class Stop(Exception):
    def __init__(self, code: int, why: str):
        super().__init__(why)
        self.code = code


def _slash(path) -> str:
    text = str(path).replace("\\", "/")
    return text[:1].upper() + text[1:] if re.match(r"[a-z]:", text) else text


def _state_file() -> Path:
    home = os.environ.get("HERDR_APP_HOME") or Path.home() / ".config" / "herdr-app"
    return Path(home) / "working-note" / "state.json"


def _read(path: Path):
    """The text and its data. The panel makes the folder when it starts, the file later."""
    if not path.parent.is_dir():
        raise Stop(4, "the working note panel is not installed in Herdr")
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None, {"version": 1, "projects": {}, "sessions": {}}
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    if not isinstance(data, dict) or not isinstance(data.setdefault("sessions", {}), dict):
        raise Stop(1, f"{path} has a mistake in it; nothing is changed")
    return text, data


def _note(data: dict, terminal: str):
    entry = data["sessions"].get(terminal)
    note = entry.get("note") if isinstance(entry, dict) else None
    return note if isinstance(note, str) and note else None


def _repo(cwd: Path) -> Path:
    """The main folder of the repo, so that a worktree uses the same docs folder; else cwd."""
    r = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--show-toplevel", "--git-common-dir"],
                       cwd=cwd, capture_output=True, text=True, encoding="utf-8")
    lines = r.stdout.splitlines()
    if r.returncode or len(lines) < 2:
        return cwd
    common = Path(lines[1])
    return common.parent if common.name == ".git" else Path(lines[0])


def _live():
    """Ids of the open terminals; None when Herdr does not say."""
    try:
        r = subprocess.run(["hc", "ls", "--json"], capture_output=True, text=True, encoding="utf-8", timeout=10)
        return {t["address"] for t in json.loads(r.stdout)}
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
        return None


def _real(path) -> str:
    # A docs folder can be a link, so one file can have two paths.
    return os.path.normcase(os.path.realpath(path))


def _free(docs: Path, name, taken: set) -> Path:
    clean = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")[:60]
    names = ["working-notes", *([f"working-notes-{clean}"] if clean else [])]
    names += [f"{names[-1]}-{n}" for n in range(2, 100)]
    for each in names:
        path = docs / f"{each}.md"
        if _real(path) not in taken:
            return path
    raise Stop(1, f"too many working notes in {docs}")


def make(terminal: str, name) -> str:
    state = _state_file()
    live = _live()
    for _ in range(5):
        text, data = _read(state)
        have = _note(data, terminal)
        if have:
            return have
        others = [t for t in data["sessions"] if t != terminal and (live is None or t in live)]
        repo = _repo(Path.cwd())
        path = _free(repo / "docs", name, {_real(n) for n in (_note(data, t) for t in others) if n})
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
        now = int(time.time() * 1000)
        data["sessions"][terminal] = {"note": _slash(path), "project": _slash(repo), "at": now, "seen": now}
        fresh = state.with_name(f"state.json.{os.getpid()}.tmp")
        fresh.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        try:
            # The panel writes this file too: start again when it did so in the meantime.
            if _read(state)[0] == text:
                os.replace(fresh, state)
                return _slash(path)
        except PermissionError:
            time.sleep(.05)
        finally:
            fresh.unlink(missing_ok=True)
    raise Stop(1, f"{state} is busy; try again")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="working_note")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("path")
    sub.add_parser("make").add_argument("--name")
    a = p.parse_args(argv)
    try:
        terminal = os.environ.get("HC_TERMINAL_ID")
        if not terminal:
            raise Stop(4, "this is not a Herdr terminal")
        note = make(terminal, a.name) if a.cmd == "make" else _note(_read(_state_file())[1], terminal)
        if not note:
            raise Stop(3, "this agent has no note")
    except Stop as e:
        print(f"working_note: {e}", file=sys.stderr)
        return e.code
    sys.stdout.reconfigure(encoding="utf-8")
    print(note)
    return 0


if __name__ == "__main__":
    sys.exit(main())
