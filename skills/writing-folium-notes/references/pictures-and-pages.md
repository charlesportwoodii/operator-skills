# Pictures and pages for a Folium note

Folium is dark. A white picture glares, and dark text on a transparent picture cannot be read.

| Use | Color |
|---|---|
| Ground of a picture or page | `#1f2322` |
| Panel, empty part of a bar | `#2b302e` |
| Lines | `#434b47` |
| Text, soft text | `#e6e4dc`, `#b5bab4` |
| The one thing to look at | `#e2a878` |
| Good, warning, bad | `#93c39a`, `#e6c07a`, `#d99a9a` |
| More series | `#86b8c4`, `#b7a3d0` |

Give the accent to the one bar, box or line that matters, and gray (`#929993`) to the rest. Say the meaning in words too, not by color alone.

## SVG pictures

- 800 wide and at most about 450 high (a phone screen: up to 700, or two screens side by side), with `width`, `height` and `viewBox`. The note makes it smaller to fit, never larger. More than about 8 bars: show the ones that matter, and the rest in the table.
- Text of 20 or more. Labels directly on the bars and lines, not in a legend.
- Only the fonts of the system: `font-family="system-ui, sans-serif"`. A picture cannot load a font, a style sheet or another picture.
- SVG text does not wrap. Count about 11 units for each letter at size 20, and break lines yourself.

```svg
<svg xmlns="http://www.w3.org/2000/svg" width="800" height="230" viewBox="0 0 800 230" font-family="system-ui, sans-serif" font-size="20">
  <rect width="800" height="230" rx="18" fill="#1f2322"/>
  <text x="30" y="44" fill="#e6e4dc" font-size="24" font-weight="700">Search time with 20,000 notes</text>
  <text x="30" y="98" fill="#b5bab4">2.3</text>
  <rect x="160" y="78" width="28" height="28" rx="6" fill="#929993"/>
  <text x="200" y="99" fill="#e6e4dc">210 ms</text>
  <text x="30" y="146" fill="#b5bab4">2.4</text>
  <rect x="160" y="126" width="500" height="28" rx="6" fill="#e2a878"/>
  <text x="672" y="147" fill="#e6e4dc" font-weight="700">3,900 ms</text>
  <text x="30" y="194" fill="#b5bab4">With the fix</text>
  <rect x="160" y="174" width="25" height="28" rx="6" fill="#93c39a"/>
  <text x="197" y="195" fill="#e6e4dc">190 ms</text>
</svg>
```

A diagram has the same parts: boxes with a line of `#434b47`, the one that matters with a line of the accent, and arrows between them.

```svg
<svg xmlns="http://www.w3.org/2000/svg" width="800" height="150" viewBox="0 0 800 150" font-family="system-ui, sans-serif" font-size="20" text-anchor="middle">
  <defs><marker id="tip" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L10 5L0 10z" fill="#929993"/></marker></defs>
  <rect width="800" height="150" rx="18" fill="#1f2322"/>
  <g fill="#2b302e" stroke="#434b47" stroke-width="2">
    <rect x="30" y="35" width="200" height="80" rx="12"/>
    <rect x="300" y="35" width="200" height="80" rx="12" stroke="#e2a878"/>
    <rect x="570" y="35" width="200" height="80" rx="12"/>
  </g>
  <g stroke="#929993" stroke-width="3" marker-end="url(#tip)"><path d="M234 75H294"/><path d="M504 75H564"/></g>
  <g fill="#e6e4dc">
    <text x="130" y="82">Find the hits</text>
    <text x="400" y="70" font-weight="700">Open each file</text><text x="400" y="98" fill="#e2a878">3,400 ms</text>
    <text x="670" y="82">Draw the list</text>
  </g>
</svg>
```

## HTML pages

**Size.** In a note, a page is laid out 1400 px wide and then made smaller to fit a column of 550 to 900 px, so 16 px text becomes 6 to 10 px. In a tab of its own it has its real width. Size the text by the width, and all else in `rem`: `clamp(17px, 2.2vw, 30px)`. In a note, about the first 600 px of the height show without a scroll: put the title, the controls and the result there.

**What works.** Scripts in the page, `localStorage` (1 MB), WebGL, `data:` and `blob:` addresses.

**What does not.** The network (no CDN, no web fonts), `fetch` also for a file beside the page, `alert`, `confirm`, `prompt`, new windows, downloads. So one file holds all: the data as a constant in the script, small pictures as `data:` addresses. A link to a website belongs in the note.

**Name.** `<title>` is the name in the library.

```html
<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Timing explorer</title>
<style>
  :root { color-scheme: dark; font-size: clamp(17px, 2.2vw, 30px); }
  body { margin: 0; padding: 1.2rem 1.4rem; background: #1f2322; color: #e6e4dc; font: 1rem/1.45 system-ui, sans-serif; }
  h1 { margin: 0 0 .8rem; font-size: 1.35rem; }
  button { min-height: 44px; padding: .3rem .9rem; border: 0; border-radius: 2rem; background: #2b302e; color: inherit; font: inherit; }
  button[aria-pressed="true"] { background: #e2a878; color: #1c1713; }
  output { display: block; margin-top: 1rem; font-size: 2.2rem; font-weight: 700; }
</style>
<h1>How long does a search take?</h1>
<div id="sizes"></div>
<output id="time"></output>
<script>
  const TIMES = { "1,000 notes": [160, 35], "20,000 notes": [3900, 190] };
  const sizes = document.getElementById("sizes");
  function show(size) {
    for (const b of sizes.children) b.setAttribute("aria-pressed", b.textContent === size);
    const [now, fixed] = TIMES[size];
    document.getElementById("time").textContent = `${now} ms now, ${fixed} ms with the fix`;
  }
  for (const size of Object.keys(TIMES)) {
    const b = document.createElement("button");
    b.textContent = size;
    b.onclick = () => show(size);
    sizes.append(b, " ");
  }
  show("20,000 notes");
</script>
</html>
```

## Look at it

Render at the sizes that Folium uses, then open the image. Edge is in `C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe` on Windows. Write a space in the address as `%20`, and use a temp folder for the profile:

```
"<chrome or msedge>" --headless --user-data-dir="<temp folder>" --screenshot="<out.png>" --window-size=1400,620 "file:///<path of the page>"
```

For an SVG use `800,<its height>`. Render a page at `500,900` too, for the phone. If a page has buttons, look at its other states too. In the image of 1400, the text must still be readable when you make the image 550 wide.
