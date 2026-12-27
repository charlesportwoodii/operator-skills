"""Find the `Rules card:` and `Ledger file:` lines in an agent prompt.

A line may start with `- `, `* `, `> ` or `**`, and the key is case-insensitive. Lines inside
code fences are ignored. CRLF, LF and CR all end a line. A value must be non-empty and
must not be a placeholder (starts with `<` and ends with `>`).
"""
import re

_LINE = re.compile(r"^[ \t]*(?:[>*-][ \t]*)*"
                   r"(rules card|ledger file)[ \t]*:[ \t]*(?:\*\*)?[ \t]*(.*?)[ \t]*$", re.I)
_FENCE = re.compile(r"^[ \t]*(```|~~~)")


def _clean(value: str) -> str:
    value = value.strip()
    while value.endswith("**"):
        value = value[:-2].rstrip()
    return value.strip("`'\" \t")


def values(prompt: str, key: str) -> list[str]:
    """Every usable value of the line `key:` (`rules card` or `ledger file`), in order."""
    out = []
    fenced = False
    for line in re.split(r"\r\n|\r|\n", prompt or ""):
        if _FENCE.match(line):
            fenced = not fenced
            continue
        if fenced:
            continue
        m = _LINE.match(line)
        if not m or m.group(1).lower() != key:
            continue
        v = _clean(m.group(2))
        if v and not (v.startswith("<") and v.endswith(">")):
            out.append(v)
    return out
