"""Read and write the build ledger.

Line format: `<ISO-8601 local time> | <event> | <scope> | <details>`.
The first line of ledger.md is `# Ledger: <plan path>`. Any event word is accepted
when reading; EVENTS lists the ones the plan names.
"""
import glob
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

EVENTS = ("dispatch", "checkpoint", "review-clean", "review-parked", "death", "replace",
          "awaiting-operator", "done", "warning")

# A leading time on an agent's line: ISO date-time (optional zone) or HH:MM[:SS], then an
# optional `|` or `-`. Shared by Observed: lines here and Task Completed in liveness.
LEAD_TIME = re.compile(
    r"^(?:\d{4}-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d)?(?:Z|[+-]\d\d:?\d\d)?|\d\d?:\d\d(?::\d\d)?)"
    r"\s*(?:\||-)?\s*")

_OBSERVED_RE =re.compile(r"^Observed:\s*(.+?)\s+--\s+(.*?)\s*$")


@dataclass
class Event:
    time: str
    event: str
    scope: str
    details: str


def _file(ledger_dir) -> Path:
    return Path(ledger_dir) / "ledger.md"


def append(ledger_dir, event: str, scope: str, details: str = "", plan: str | None = None) -> None:
    """Add one line, ended like the file (CRLF if the file has CRLF, else LF). Creates ledger.md (with the `# Ledger:` line) if missing."""
    f = _file(ledger_dir)
    f.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().astimezone().isoformat(timespec="seconds")
    line = " | ".join((stamp, event, scope, " ".join(details.split("\n")))).encode("utf-8") + b"\n"
    if not f.exists():
        head = f"# Ledger: {plan or ''}".rstrip() + "\n"
        f.write_bytes(head.encode("utf-8") + line)
        return
    existing = f.read_bytes()
    crlf = b"\r\n" in existing  # keep the file's own line ending
    if crlf:
        line = line[:-1] + b"\r\n"
    with open(f, "ab") as fh:
        if existing and not existing.endswith(b"\n"):
            fh.write(b"\r\n" if crlf else b"\n")
        fh.write(line)


def events(ledger_dir, errors: str = "strict") -> list[Event]:
    """Ledger lines. errors="replace" reads bad bytes as U+FFFD (liveness); task-done keeps strict."""
    f = _file(ledger_dir)
    if not f.exists():
        return []
    out = []
    for ln in f.read_text(encoding="utf-8", errors=errors).split("\n"):
        ln = ln.rstrip("\r")
        if not ln.strip() or ln.startswith("#"):
            continue
        parts = ln.split(" | ", 3)
        if len(parts) < 3:
            continue
        out.append(Event(parts[0].strip(), parts[1].strip(), parts[2].strip(),
                         parts[3].strip() if len(parts) > 3 else ""))
    return out


def observed(ledger_dir, n: str, errors: str = "strict") -> dict[str, str]:
    """Artifact path -> text, from `Observed: <path> -- <text>` lines in `*-task-<n>.md`."""
    result: dict[str, str] = {}
    pattern = str(Path(glob.escape(str(ledger_dir))) / f"*-task-{glob.escape(str(n))}.md")
    for name in sorted(glob.glob(pattern)):
        for ln in Path(name).read_text(encoding="utf-8", errors=errors).split("\n"):
            ln = ln.rstrip("\r")
            lead = LEAD_TIME.match(ln)
            m = _OBSERVED_RE.match(ln[lead.end():] if lead else ln)
            if m:
                result[m.group(1)] = m.group(2)
    return result
