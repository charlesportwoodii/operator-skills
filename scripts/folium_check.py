"""Check notes for what Folium shows as raw text, or does not show at all.

  folium_check NOTE.md [NOTE.md ...]

One line for each problem: <file>:<line>: <what is wrong and what to write instead>. The pages and
the SVG pictures that a note embeds are checked too.
Exit 0: no problems. Exit 1: problems. Exit 2: a note cannot be read.
"""
import os
import re
import sys
from pathlib import Path
from urllib.parse import unquote

IMAGE = re.compile(r"\.(png|jpe?g|gif|webp|svg)$", re.I)
PAGE = re.compile(r"\.html?$", re.I)
WEB = re.compile(r"^(https?:)?//", re.I)
SCHEME = re.compile(r"^[a-z][a-z0-9+.-]*:", re.I)

FENCE = re.compile(r"^[\s>]*(?:[-*+]\s+|\d+[.)]\s+)?(`{3,}|~{3,})\s*([\w+-]*)")
DRAWN = {"mermaid", "plantuml", "dot", "graphviz", "math", "latex", "katex", "chart", "vega-lite"}
TAG = re.compile(r"<!--|</?(?:a|b|br|center|code|details|div|em|figure|font|hr|i|iframe|img|kbd|li|mark|ol|p|pre|small"
                 r"|span|strong|sub|summary|sup|table|td|th|tr|u|ul|video)(?:\s[^<>]*)?/?>", re.I)
WIDTHS = re.compile(r"^\s*<!--octarine-table-cols:.*-->\s*$")
WIKI = re.compile(r"(!?)\[\[([^\[\]\n]+)\]\]")
LINK = re.compile(r"(!?)\[([^\[\]\n]*)\]\(\s*(?:<([^>\n]*)>|((?:[^()\s]|\([^()\s]*\))*))(?:\s+\"[^\"]*\")?\s*\)")
DIVIDER = re.compile(r"^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$")
# A line that is not running text: it is empty, or it starts a block of its own.
BLOCK = re.compile(r"^\s*($|#{1,6}\s|>|[-*+]\s|\d+[.)]\s|\||!?\[\[[^\]]*\]\]\s*$|!\[|([-*_]\s*){3,}$)")
# The next line of a list such as the header of a plan: `Status: running`.
KEY = re.compile(r"^\s*[A-Z][\w ]{0,24}:(\s|$)")
WRAPPED = 50
# In pixels: a note beside its side panel, one letter in a table, the space in a cell, and the widest cell.
NOTE, LETTER, CELL, WIDEST = 600, 7.5, 36, 320

LOADS = re.compile(r"""<(?:script|img|iframe|source|video|audio|embed)\b[^>]*?\s(?:src|poster)\s*=\s*["']?([^"'\s>]+)"""
                   r"""|<link\b[^>]*?\shref\s*=\s*["']?([^"'\s>]+)"""
                   r"""|@import\s+(?:url\()?["']?([^"')\s;]+)|\burl\(\s*["']?([^"')]+)""", re.I)
# Library code inside a page can hold a fetch that never runs, so only one with a written address counts.
CALLS = re.compile(r"""(?<![\w.$])(?:(fetch)\(\s*["'`](?!data:|blob:)|(alert|confirm|prompt|window\.open)\s*\()""")


class Book:
    """The files that the links of one note can lead to."""

    def __init__(self, note: Path):
        self.note = note
        tops = [p for p in note.parents if (p / ".folium").is_dir() or (p / ".git").exists()]
        self.root = tops[0] if tops else note.parent
        self._names = None

    def named(self, name: str) -> list:
        if self._names is None:
            self._names = {}
            for folder, folders, files in os.walk(self.root):
                folders[:] = [f for f in folders if f == ".attachments" or not f.startswith(".") and f != "node_modules"]
                for f in files:
                    self._names.setdefault(f.lower(), []).append(Path(folder) / f)
        return self._names.get(name.lower(), [])

    def markdown(self, address: str):
        path = unquote(address.split("#")[0])
        for base in (self.note.parent, self.root):
            for each in (base / path, base / f"{path}.md"):
                if each.is_file():
                    return each
        return None

    def wiki(self, target: str):
        name = target.replace("\\", "/").rstrip("/").split("/")[-1]
        found = self.named(name) + self.named(f"{name}.md")
        own = self.note.parent / ".attachments" / self.note.name
        found.sort(key=lambda p: (p.parent != own, p.parent != self.note.parent, len(p.parts)))
        return found[0] if found else None


def _blank(text: str) -> str:
    """The line without its inline code; every other character keeps its place."""
    return re.sub(r"(`+)(?!`).+?(?<!`)\1(?!`)", lambda m: "x" * len(m[0]), text)


def _cells(line: str) -> int:
    row = line.strip().replace("\\|", "")
    return len(row.removeprefix("|").removesuffix("|").split("|"))


def _width(rows: list) -> float:
    """About how wide Folium makes a table: a column is as wide as its longest cell."""
    split = [[_shown(c) for c in re.split(r"(?<!\\)\|", r.strip().removeprefix("|").removesuffix("|"))] for r in rows]
    columns = [max(len(r[at]) if at < len(r) else 0 for r in split) for at in range(len(split[0]))]
    return sum(min(n * LETTER, WIDEST) + CELL for n in columns)


def _shown(cell: str) -> str:
    cell = WIKI.sub(lambda m: re.split(r"\\?\|", m[2])[-1], LINK.sub(lambda m: m[2], cell.strip()))
    return re.sub(r"\*\*|~~|`", "", cell)


def _links(book: Book, line: str, table: bool):
    found = [(m, m[1], re.split(r"\\?\||#", m[2])[0].strip(), None) for m in WIKI.finditer(line)]
    found += [(m, m[1], (m[3] if m[3] is not None else m[4]).strip(), m[2]) for m in LINK.finditer(line)]
    for m, mark, target, label in found:
        wiki = label is None
        if not wiki and target.startswith("#"):
            yield "a link to a heading goes nowhere in this form: write [[#The heading]]"
            continue
        if not target:
            continue
        if WEB.match(target) or SCHEME.match(target):
            if mark:
                yield "Save the picture beside the note: a picture from the web needs the network each time"
            continue
        shows = IMAGE.search(unquote(target)) or PAGE.search(unquote(target))
        if mark and not shows:
            yield f"Folium cannot show {target} in a note: it shows png, jpg, gif, webp, svg and html"
            continue
        file = book.wiki(target) if wiki else book.markdown(target)
        if file is None:
            yield f"{target} is not there"
            continue
        if not mark:
            continue
        if table or line.strip() != m[0]:
            yield f"put {target} on its own line, with nothing else on it, or it does not show"
        if PAGE.search(file.name):
            inside = file.relative_to(book.root).parts if file.is_relative_to(book.root) else file.parts
            if any(p.startswith(".") for p in inside):
                yield f"{target} is in a folder that starts with a dot, where pages do not run: put it beside the note"


def _embeds(book: Book, line: str):
    for m in WIKI.finditer(line):
        if m[1]:
            yield book.wiki(re.split(r"\\?\||#", m[2])[0].strip())
    for m in LINK.finditer(line):
        target = (m[3] if m[3] is not None else m[4]).strip()
        if m[1] and target and not SCHEME.match(target):
            yield book.markdown(target)


def note_problems(note: Path, text: str, files: set):
    """(line, problem) for each problem; the embedded files are added to `files`."""
    book = Book(note)
    lines = text.lstrip("\ufeff").split("\n")
    fence = None
    table = 0
    before = ""
    rows = []
    if lines[0].rstrip() == "---" and "---" in (l.rstrip() for l in lines[1:]):
        yield 1, "Folium shows front matter as text: remove it"
        lines = [""] * (lines.index("---", 1) + 1) + lines[lines.index("---", 1) + 1:]
    for number, raw in enumerate([*(l.rstrip("\r") for l in lines), ""], 1):
        mark = FENCE.match(raw)
        if mark:
            if fence is None:
                fence = mark[1]
                if mark[2].lower() in DRAWN:
                    yield number, f"Folium shows {mark[2]} as code: draw it as an SVG file and embed that"
            elif mark[1].startswith(fence) and not mark[2]:
                fence = None
            before, table = "", 0
            continue
        if fence is not None:
            continue
        line = _blank(raw)

        if table and "|" in line and line.strip():
            if _cells(line) != table:
                yield number, f"this row has {_cells(line)} cells and the head has {table}: write a bar in a cell as \\|"
        elif "|" in before and DIVIDER.match(line) and "|" in line:
            table = _cells(before)
            rows = [(number - 1, lines[number - 2])]
        else:
            table = 0
        if table and not DIVIDER.match(line):
            rows.append((number, raw))
        elif not table and rows:
            if _width([r for _, r in rows]) > NOTE:
                yield rows[0][0], "this table is wider than the note and is cut off: fewer columns or shorter cells"
            rows = []

        if TAG.search(line) and not WIDTHS.match(raw):
            yield number, "Folium shows HTML as text: use Markdown, or a page of its own"
        if "$$" in line:
            yield number, "Folium shows math as text: write it in words or code, or draw it"
        if re.search(r"\[\^[^\]\s]+\]", line):
            yield number, "Folium has no footnotes: put the source in the sentence or in a table"
        if re.match(r"^\s{0,3}\[[^\]^]+\]:\s*\S", line):
            yield number, "Folium does not follow reference links: write [text](address)"
        if re.match(r"^\s*>\s*\[!\w+\][+-]?\s*$", line):
            yield number, "a callout needs a title on the same line: > [!note] The title"
        if re.match(r"^ {0,3}(=+|-+)\s*$", line) and before.strip() and not BLOCK.match(before):
            yield number, "this makes the line above a heading that has no style: use #, or put an empty line before ---"
        if len(before) > WRAPPED and not BLOCK.match(before) and not BLOCK.match(line) and not KEY.match(line):
            yield number - 1, "Folium keeps each line end: write a paragraph as one line"
        for problem in _links(book, line, bool(table)):
            yield number, problem
        files.update(f for f in _embeds(book, line) if f)
        before = line


def file_problems(file: Path):
    if file.suffix.lower() == ".svg":
        head = re.search(r"<svg\b[^>]*>", file.read_text(encoding="utf-8", errors="replace"), re.S)
        if not head or not (re.search(r"\swidth\s*=", head[0]) and re.search(r"\sheight\s*=", head[0])):
            yield 1, "give the <svg> a width and a height, or it can show at a wrong size"
        return
    if not PAGE.search(file.name):
        return
    text = file.read_text(encoding="utf-8", errors="replace")
    if not re.search(r"<title[\s>]", text, re.I):
        yield 1, "the page has no <title>: the library shows it as the name"
    for m in LOADS.finditer(text):
        address = next(g for g in m.groups() if g)
        line = text.count("\n", 0, m.start()) + 1
        if WEB.match(address):
            yield line, f"{address[:80]} needs the network, which a page does not have: put it in the page"
        elif address.startswith("../"):
            yield line, f"{address[:80]} is above the folder of the page, which it cannot read"
    for m in CALLS.finditer(text):
        line = text.count("\n", 0, m.start()) + 1
        if m[1]:
            yield line, "fetch is blocked, also for a file beside the page: put the data in the page"
        else:
            yield line, f"{m[2]} does nothing in Folium: show it in the page"


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    names = sys.argv[1:] if argv is None else argv
    if not names or names[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0 if names else 2
    count = 0
    files = set()
    for name in names:
        note = Path(name).resolve()
        try:
            text = note.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as e:
            print(f"folium_check: {name} cannot be read: {e}", file=sys.stderr)
            return 2
        for line, problem in note_problems(note, text, files):
            print(f"{note.name}:{line}: {problem}")
            count += 1
    for file in sorted(files):
        for line, problem in file_problems(file):
            print(f"{file.name}:{line}: {problem}")
            count += 1
    notes = f"{len(names)} note{'s' * (len(names) != 1)}"
    print(f"folium_check: {notes}, {count or 'no'} problem{'s' * (count != 1)}")
    return 1 if count else 0


if __name__ == "__main__":
    sys.exit(main())
