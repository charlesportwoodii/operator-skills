"""Read the active-plan marker a session wrote (active/<session_id>.json).

Hooks call this and must never crash on it: a missing or bad file is None.
"""
import json
from pathlib import Path


def active_plan(session_id) -> dict | None:
    """The marker {"plan", "ledger_dir", "repo"} for this session, or None. A stale marker
    (plan file gone, Status superseded, plan not a string) is None."""
    try:
        from oplib import marker
        if not marker.valid_session(session_id):
            return None
        from oplib.paths import state_root
        data = marker.read_marker(state_root() / "active" / f"{session_id}.json")
        return data if marker.is_live(data) else None
    except Exception:
        return None


def _decode(data: bytes) -> str:
    """Text of a list file saved by any shell: UTF-8 (with or without BOM) or UTF-16
    (Windows PowerShell 5.1 `>>` writes UTF-16LE with a BOM)."""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    if len(data) >= 2 and (data[1:2] == b"\x00" or data[0:1] == b"\x00"):
        return data.decode("utf-16-be" if data[0:1] == b"\x00" else "utf-16-le")
    return data.decode("utf-8-sig")


def launched_pids(plan: dict | None) -> set[str]:
    """PIDs listed in the plan's launched-pids.txt (one per line; blanks and
    lines that start with # are ignored). Empty set if there is no file."""
    try:
        if not plan or not plan.get("ledger_dir"):
            return set()
        folder = Path(plan["ledger_dir"])
        if not folder.is_absolute() and plan.get("repo"):
            folder = Path(plan["repo"]) / folder
        text = _decode((folder / "launched-pids.txt").read_bytes())
    except Exception:
        return set()
    out = set()
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            out.add(line)
    return out
