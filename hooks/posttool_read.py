"""PostToolUse entry for the Read tool.

An image file that a session reads is recorded: its absolute path goes to
imagereads/<session_id>/<sha1 of the normalised path>.txt (one file per image, holding the
path; no appends, so parallel hooks lose nothing and repeats dedupe). task-done reads this. This runs
with or without an active plan. Prints nothing, ever. Any error adds one line to hooklog.
"""
import hashlib
import os
import re
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "scripts"))

BAD_CHARS = "\n\r\0"
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}


_GIT_BASH = re.compile(r"^/([A-Za-z])/(.*)$")


def resolve(path: str, cwd) -> Path:
    """Absolute path. A Git Bash /c/... path becomes C:/... (Windows only); a relative path
    is read against the hook input's cwd when present."""
    if os.name == "nt":
        m = _GIT_BASH.match(path)
        if m:
            path = f"{m.group(1).upper()}:/{m.group(2)}"
    p = Path(path)
    if not p.is_absolute() and isinstance(cwd, str) and cwd.strip():
        p = Path(cwd) / p
    return p.resolve()


def _write_once(target: Path, text: str) -> None:
    """Create target with text through a temp file and os.replace. No append, so parallel
    hooks never lose or mix a record. An existing record is left alone."""
    if target.exists():
        return
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=target.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(text.encode("utf-8"))
        for attempt in range(20):
            try:
                os.replace(tmp, target)
                return
            except PermissionError:
                if target.exists():
                    break  # another hook wrote the same record
                if attempt == 19:
                    raise
                time.sleep(0.025)
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def record(data: dict) -> None:
    if data.get("tool_name") not in (None, "Read"):
        return
    tin = data.get("tool_input")
    path = tin.get("file_path") if isinstance(tin, dict) else None
    session = data.get("session_id")
    if not isinstance(path, str) or not path.strip() or any(c in path for c in BAD_CHARS):
        return
    from oplib import marker
    if not marker.valid_session(session):
        return
    if Path(path).suffix.lower() not in IMAGE_EXT:
        return
    full = resolve(path, data.get("cwd"))
    from oplib.paths import state_root
    folder = state_root() / "imagereads" / session
    folder.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha1(os.path.normcase(str(full)).encode("utf-8")).hexdigest()
    _write_once(folder / f"{key}.txt", str(full))


def main():
    try:
        import oplib_hook
        data = oplib_hook.read_input()
        if isinstance(data, dict):
            record(data)
    except BaseException as e:
        if isinstance(e, (KeyboardInterrupt, SystemExit)):
            raise
        try:
            import oplib_hook
            oplib_hook.log_failure("posttool_read", e)
        except Exception:
            pass


if __name__ == "__main__":
    main()
