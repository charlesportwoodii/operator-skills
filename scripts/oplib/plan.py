"""Read and update plan files.

A plan has a header (`Key: value` lines), `## Phase N: Name` headings, and
`### Task <id>: Title` sections. Task ids are strings ("3", "3b").
Writes work on bytes, so line endings and every other byte stay as they were.
"""
import os
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

HEADER_KEYS = ("Status", "Spec", "Ledger", "Rules card", "Mode", "Check command",
               "Global constraints")

# Task headings: `### Task 3: T`, `### Task 3b: T`, `### Task 3.1: T`, `### Task 3 - T`, `### Task 3 : T`.
_TASK_RE = re.compile(r"^### Task (\w+(?:\.\w+)*)(?:\s*:|\s+[-–—])\s*(.*?)\s*$")
_RISK_RE = re.compile(r"^\s*risk:\s*high\b", re.I)
_FENCE_RE = re.compile(r"^\s*(```+|~~~+)")
_BOM = b"\xef\xbb\xbf"
_PHASE_RE = re.compile(r"^## (Phase\b.*?)\s*$")
_HEADING_RE = re.compile(r"^#{1,3} ")
_BOX_RE = re.compile(r"^\s*[-*] \[( |x|X)\]")
_KEY_RE = re.compile(r"^([A-Za-z][A-Za-z ]*):\s*(.*?)\s*$")
_PROOF_KEY_RE = re.compile(r"^- (What must be true|How|Test|Artifact):\s*(.*?)\s*$")


@dataclass
class Proof:
    must_be_true: str = ""
    how: str = ""
    test: str | None = None
    artifacts: list[str] = field(default_factory=list)
    operator: bool = False
    has_test_line: bool = False  # a `Test:` line exists, even if blank


@dataclass
class Task:
    n: str
    title: str
    phase: str
    risk_high: bool = False
    boxes: list[tuple[int, bool]] = field(default_factory=list)
    proof: Proof = field(default_factory=Proof)


@dataclass
class Plan:
    header: dict[str, str]
    tasks: list[Task]
    phases: dict[str, list[str]]


def _lines(data: bytes) -> list[str]:
    text = data.decode("utf-8-sig")  # a UTF-8 BOM is not part of the first line
    return [ln.rstrip("\r") for ln in text.split("\n")]


def _fenced(lines: list[str]) -> list[bool]:
    """True for each line inside a ``` or ~~~ fence, including the fence lines themselves."""
    out, fence = [], None
    for ln in lines:
        m = _FENCE_RE.match(ln)
        if fence is None:
            if m:
                fence = m.group(1)[0]
            out.append(m is not None)
        else:
            out.append(True)
            if m and m.group(1)[0] == fence and not ln.strip().strip(fence):
                fence = None
    return out


def _parse_proof(lines: list[str]) -> Proof:
    """lines: the lines after `Proof:`. Stops at `Done when`, a heading, a fence, or a blank
    line that is followed by something other than a proof field (or its continuation)."""
    fields: dict[str, str] = {}
    key = None
    for j, ln in enumerate(lines):
        if not ln.strip():
            nxt = next((x for x in lines[j + 1:] if x.strip()), "")
            if _PROOF_KEY_RE.match(nxt) or (key and nxt[:1] in (" ", "\t")):
                continue
            break
        if ln.startswith("Done when") or _HEADING_RE.match(ln) or _FENCE_RE.match(ln):
            break
        m = _PROOF_KEY_RE.match(ln)
        if m:
            key = m.group(1)
            fields[key] = m.group(2)
        elif key and ln[:1] in (" ", "\t"):
            fields[key] = (fields[key] + " " + ln.strip()).strip()
        else:
            key = None
    test = fields.get("Test")
    if test is not None:
        test = test.strip()
        if len(test) >= 2 and test.startswith("`") and test.endswith("`") and "`" not in test[1:-1]:
            test = test[1:-1].strip()
        test = test or None
    how = fields.get("How", "")
    arts = [a.strip() for a in fields.get("Artifact", "").split(",") if a.strip()]
    return Proof(must_be_true=fields.get("What must be true", ""), how=how, test=test,
                 artifacts=arts, operator=how.lower().startswith("operator proof"),
                 has_test_line="Test" in fields)


def parse(data: bytes) -> Plan:
    lines = _lines(data)
    header: dict[str, str] = {}
    tasks: list[Task] = []
    phases: dict[str, list[str]] = {}
    phase = ""
    cur: Task | None = None
    in_header = True
    fenced = _fenced(lines)
    for i, ln in enumerate(lines):
        if fenced[i]:
            continue
        pm = _PHASE_RE.match(ln)
        tm = _TASK_RE.match(ln)
        if pm or tm or ln.startswith("## ") or ln.startswith("### "):
            in_header = False
        if pm:
            phase = pm.group(1)
            cur = None
            continue
        if tm:
            cur = Task(n=tm.group(1), title=tm.group(2), phase=phase)
            tasks.append(cur)
            phases.setdefault(phase, []).append(cur.n)
            continue
        if ln.startswith("## ") or ln.startswith("### "):
            cur = None
            continue
        if in_header:
            m = _KEY_RE.match(ln)
            if m and m.group(1) in HEADER_KEYS and m.group(1) not in header:
                header[m.group(1)] = m.group(2)
            continue
        if cur is None:
            continue
        bm = _BOX_RE.match(ln)
        if bm:
            cur.boxes.append((i + 1, bm.group(1) in ("x", "X")))
        elif _RISK_RE.match(ln):
            cur.risk_high = True
        elif ln.strip() == "Proof:":
            cur.proof = _parse_proof(lines[i + 1:])
    if not tasks:
        phases = {}
    return Plan(header=header, tasks=tasks, phases=phases)


def load(path) -> Plan:
    return parse(Path(path).read_bytes())


def write_atomic(path, data: bytes) -> None:
    """Write through a temp file in the same folder, then os.replace. A crash or an
    error leaves the old file whole."""
    p = Path(path)
    fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=p.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.replace(tmp, p)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def tick_task(path, n: str) -> None:
    """Set every `- [ ]` box in task n to `- [x]`. All other bytes stay the same."""
    p = Path(path)
    data = p.read_bytes()
    parts = data.split(b"\n")
    found = False
    inside = False
    texts = [raw.decode("utf-8", errors="replace").rstrip("\r") for raw in parts]
    if texts and texts[0].startswith("﻿"):
        texts[0] = texts[0][1:]
    fenced = _fenced(texts)
    for i, raw in enumerate(parts):
        if fenced[i]:
            continue
        ln = texts[i]
        tm = _TASK_RE.match(ln)
        if tm:
            inside = tm.group(1) == str(n)
            found = found or inside
            continue
        if ln.startswith("## ") or ln.startswith("### "):
            inside = False
            continue
        if inside:
            m = re.match(rb"^(\s*[-*] \[) (\])", raw)
            if m:
                parts[i] = m.group(1) + b"x" + raw[m.end(1) + 1:]
    if not found:
        raise KeyError(f"no task {n} in {p}")
    new = b"\n".join(parts)
    if new != data:
        write_atomic(p, new)


def set_status(path, value: str) -> None:
    """Replace the value on the first `Status:` line of the header (the lines before the
    first `##` or `###` heading, outside code fences). Line ending and BOM stay.
    ValueError if value holds a line break."""
    if "\n" in value or "\r" in value:
        raise ValueError("status value must be one line")
    p = Path(path)
    data = p.read_bytes()
    parts = data.split(b"\n")
    texts = [raw.decode("utf-8", errors="replace").rstrip("\r") for raw in parts]
    if texts and texts[0].startswith("﻿"):
        texts[0] = texts[0][1:]
    fenced = _fenced(texts)
    for i, raw in enumerate(parts):
        if fenced[i]:
            continue
        if texts[i].startswith(("## ", "### ")):
            break  # the header ends at the first phase or task heading
        if texts[i].startswith("Status:"):
            eol = b"\r" if raw.endswith(b"\r") else b""
            bom = _BOM if i == 0 and raw.startswith(_BOM) else b""
            parts[i] = bom + b"Status: " + value.encode("utf-8") + eol
            write_atomic(p, b"\n".join(parts))
            return
    raise KeyError(f"no Status line in the header of {p}")
