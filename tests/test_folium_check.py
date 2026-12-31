"""folium_check: finds what Folium would show as raw text, or would not show at all."""
import subprocess
import sys

import pytest

from conftest import ROOT

SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="800" height="300" viewBox="0 0 800 300"/>'


@pytest.fixture
def book(tmp_path):
    (tmp_path / ".folium").mkdir()
    (tmp_path / "Reports" / ".attachments" / "Speed.md").mkdir(parents=True)
    (tmp_path / "Reports" / ".attachments" / "Speed.md" / "bars.svg").write_text(SVG, encoding="utf-8")
    (tmp_path / "Reports" / "Explore.html").write_text("<title>Explore</title><p>Hi</p>", encoding="utf-8")
    (tmp_path / "Plan.md").write_text("Plan\n", encoding="utf-8")
    return tmp_path


def run(*names):
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "folium_check.py"), *map(str, names)],
                          capture_output=True, text=True, encoding="utf-8")


def check(book, text):
    note = book / "Reports" / "Speed.md"
    note.write_text(text, encoding="utf-8")
    return run(note)


GOOD = """# Speed

> [!warning] Decide: ship the fix now
> It is ready.

![Search is slow above 1,000 notes](.attachments/Speed.md/bars.svg)

![[Explore.html]]

| Way | Time | Note |
|---|---|---|
| Cache | 190 ms | [[Plan\\|the plan]] |

One long line that says what this part is about, and then says some more about it.

A short line
- a list item with `<br>` in code
- [ ] a task, see [[Plan#Next]] and [the site](https://example.com)

---

```html
<br> [^1] $$x$$
[[gone]]
```
"""


def test_good_note_passes(book):
    r = check(book, GOOD)
    assert (r.returncode, r.stdout.strip()) == (0, "folium_check: 1 note, no problems")


@pytest.mark.parametrize("text, line, word", [
    ("---\ntags: a\n---\n\nText\n", 1, "front matter"),
    ("One\n\n```mermaid\ngraph TD\n```\n", 3, "mermaid"),
    ("One<br>two\n", 1, "HTML"),
    ("<details>\n", 1, "HTML"),
    ("<!-- hidden -->\n", 1, "HTML"),
    ("$$x^2$$\n", 1, "math"),
    ("A claim.[^1]\n", 1, "footnote"),
    ("> [!note]\n> Text\n", 1, "title"),
    ("Title\n=====\n", 2, "heading"),
    ("Some text\n---\n", 2, "heading"),
    ("See [the plan][p].\n\n[p]: Plan.md\n", 3, "reference"),
    ("See ![[Explore.html]] here\n", 1, "own line"),
    ("| A |\n|---|\n| ![[bars.svg]] |\n", 3, "own line"),
    ("See [below](#next-part).\n\n# Next part\n", 1, "[[#"),
    ("![x](nothing.png)\n", 1, "not there"),
    ("[[Nowhere]]\n", 1, "not there"),
    ("![x](https://example.com/a.png)\n", 1, "Save"),
    ("![x](file.pdf)\n", 1, "cannot show"),
    ("| A | B |\n|---|---|\n| [[Plan|the plan]] | 2 |\n", 3, "cells"),
    ("| Option | Work | Memory | Search time, 20,000 notes | Risk |\n|---|---|---|---|---|\n"
     "| Store the text in the index | 2 days | 0 | 140 ms (estimate) | The index format changes |\n", 1, "wider"),
    ("This is the first half of a paragraph that somebody has wrapped by hand\nat 72 columns.\n", 1, "one line"),
])
def test_finds(book, text, line, word):
    r = check(book, text)
    assert r.returncode == 1, r.stdout
    assert any(f"Speed.md:{line}: " in each and word in each for each in r.stdout.splitlines()), r.stdout


@pytest.mark.parametrize("page, word", [
    ('<title>T</title><script src="https://cdn.example.com/x.js"></script>', "network"),
    ('<title>T</title><style>@import url("https://x.example/a.css")</style>', "network"),
    ("<title>T</title><script>fetch('data.json')</script>", "fetch"),
    ("<title>T</title><script>alert(1)</script>", "alert"),
    ('<title>T</title><img src="../a.png">', "above"),
    ("<p>no title</p>", "<title>"),
])
def test_finds_in_an_embedded_page(book, page, word):
    (book / "Reports" / "Explore.html").write_text(page, encoding="utf-8")
    r = check(book, "![[Explore.html]]\n")
    assert r.returncode == 1
    assert "Explore.html" in r.stdout and word in r.stdout


def test_a_link_in_a_page_to_the_web_is_no_load(book):
    page = '<title>T</title><a href="https://example.com">x</a>'
    (book / "Reports" / "Explore.html").write_text(page, encoding="utf-8")
    assert check(book, "![[Explore.html]]\n").returncode == 0


def test_key_and_value_lines_are_no_wrapped_paragraph(book):
    text = "Ledger: docs/findings/a-plan-with-a-long-name-for-this-test/ledger.md\nMode: inline\nFiles:\n- a\n"
    assert check(book, text).returncode == 0


def test_library_code_in_a_page_is_no_load(book):
    page = "<title>T</title><script>fetch(new Request(u)); fetch('data:text/plain,x'); this.confirm(1)</script>"
    (book / "Reports" / "Explore.html").write_text(page, encoding="utf-8")
    assert check(book, "![[Explore.html]]\n").returncode == 0


def test_page_in_a_dot_folder_does_not_run(book):
    (book / "Reports" / ".attachments" / "Speed.md" / "Map.html").write_text("<title>M</title>", encoding="utf-8")
    r = check(book, "![Map](.attachments/Speed.md/Map.html)\n")
    assert r.returncode == 1 and "dot" in r.stdout


def test_svg_without_a_size(book):
    (book / "Reports" / "a.svg").write_text('<svg viewBox="0 0 1 1"/>', encoding="utf-8")
    r = check(book, "![x](a.svg)\n")
    assert r.returncode == 1 and "width" in r.stdout


def test_missing_note(tmp_path):
    assert run(tmp_path / "no.md").returncode == 2
