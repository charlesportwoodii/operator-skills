"""Active-plan marker helpers: session id check, safe read, live check, atomic write.

Marker: {"plan": <abs plan path>, "ledger_dir": <abs ledger dir>, "repo": <abs repo root>}
in <state_root>/active/<session_id>.json.
"""
import json
import os
import re
import tempfile
import time
from pathlib import Path

_SESSION = re.compile(r"[A-Za-z0-9._-]{1,128}")
# Only `superseded` ends a plan. `done` stays live: the final whole-plan review runs after
# the last task closes and its agent must still be checked.
_DEAD_STATUS = re.compile(r"superseded(?![\w-])", re.I)


def valid_session(session) -> bool:
    return (isinstance(session, str) and _SESSION.fullmatch(session) is not None
            and session not in (".", ".."))


def read_marker(path):
    """The marker dict, or None. An empty or unreadable file is read once more after
    25 ms (a writer may be mid-replace), then counts as no marker."""
    for attempt in (0, 1):
        try:
            text = Path(path).read_text(encoding="utf-8")
        except FileNotFoundError:
            return None
        except OSError:
            text = ""
        try:
            data = json.loads(text)
            return data if isinstance(data, dict) else None
        except ValueError:
            pass
        if attempt == 0:
            time.sleep(0.025)
    return None


def is_live(marker) -> bool:
    """False when plan is not a string or empty, the plan file is gone, or its Status is
    `superseded` (whole word, any case, `*` and backticks around it ignored)."""
    try:
        if not isinstance(marker, dict):
            return False
        plan = marker.get("plan")
        if not isinstance(plan, str) or not plan.strip():
            return False
        plan_file = Path(plan)
        repo = marker.get("repo")
        if not plan_file.is_absolute() and isinstance(repo, str) and repo:
            plan_file = Path(repo) / plan_file  # markers hold absolute paths; be lenient
        if not plan_file.is_file():
            return False
        if not isinstance(marker.get("ledger_dir"), str):
            return False
        if marker.get("repo") is not None and not isinstance(marker.get("repo"), str):
            return False
        try:
            from oplib import plan as planlib
            status = str(planlib.load(plan_file).header.get("Status", ""))
        except Exception:
            return True  # cannot tell: keep the plan active
        return _DEAD_STATUS.match(status.strip().strip("*` \t")) is None
    except Exception:
        return False


def write_marker(path, data: dict) -> None:
    """Temp file in the same folder, then os.replace (retried on PermissionError, which
    Windows raises while a reader holds the file)."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=p.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(json.dumps(data).encode("utf-8"))
        for attempt in range(20):
            try:
                os.replace(tmp, p)
                return
            except PermissionError:
                if attempt == 19:
                    raise
                time.sleep(0.025)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
