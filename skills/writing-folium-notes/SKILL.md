---
name: writing-folium-notes
description: Use when writing something the operator will read or look at - a report, findings, a summary, a comparison, a spec or design doc, a guide, a hand-over, or an artifact such as a page, viewer, map, dashboard or chart - and when a picture, table, callout, link or embedded page in a Folium note shows wrong or as raw text.
---

# Writing Folium notes

The operator reads in Folium, a dark Markdown notebook app that shows pictures and live HTML pages inside a note. The deliverable is a **note**. Pictures and pages are parts of it: an HTML artifact gets a note that says what it is and embeds it.

This is for what the operator reads. Ledgers, briefs and rules cards stay plain. When another skill gives a document its parts (a spec, a plan), those parts and their order win over the shape below, and the rest of this skill still applies.

## Where the files go

The operator's instructions choose the folder. If they name none, use the folder beside related notes.

```
Search slowdown.md                          the note; its name is its title
Timing explorer.html                        a page, beside the note
.attachments/Search slowdown.md/speed.svg   the pictures of this note
```

A note with two or more files beside it gets a folder of its own. A page in a dot folder does not run. Pictures in `.attachments/<note file name>/` move with the note.

## The shape of a note

In this order. Leave out a part that has nothing to say.

1. **`# Title`**, the same as the file name, so that it shows once. Use a name, not a question: a file name cannot hold `?` or `:`. When the file name is fixed, such as `2026-01-31-search-design.md`, the title is the plain name.
2. **The answer**, in one to three sentences. After it, a callout if the operator must decide or do something.
3. **The picture that explains the answer**: a chart, screenshot, diagram or page.
4. **One small table of the key facts**, about 3 to 6 rows. If the picture is a chart, this is the table with its exact numbers. Do not repeat it further down.
5. **The parts**, each under a `##` that says something ("Reading files takes 87% of the time", not "Analysis"). Each part has a picture or a table where one shows it better than words. Options to choose from come first, then the reasons, then steps to follow.
6. **What is not tested or not known**, also what you found missing yourself, and then the details that only some readers need.

````markdown
# Search slowdown

Search takes 3.9 s in large notebooks since 2.4, because every hit opens its file again. Putting the cache back makes it 0.19 s.

> [!important] Decide: ship the fix in 2.4.1, or wait for 2.5?
> I recommend 2.4.1. It is one hour of work, and the risk is low.

![Since 2.4 the time grows with the notebook](<.attachments/Search slowdown.md/speed.svg>)

| | Now | With the fix |
|---|---|---|
| 1,000 notes | 160 ms | 35 ms |
| 20,000 notes | **3,900 ms** | **190 ms** |

## Try your own notebook size

![[Timing explorer.html]]

## Reading files takes 87% of the time

Each hit calls `TextSource::load`. See [[Text cache]] for how it worked before.
````

## What Folium shows

| You want | Write | Know |
|---|---|---|
| Paragraph | one long line | Each line end in the file is a line end on the screen. |
| Callout | `> [!warning] Title`, then `> text` | The title must be on the first line. All kinds have one color, so the title carries the meaning. |
| Picture | `![Caption](<path>)` alone on its line | The text in `[ ]` shows as the caption: one short sentence with the point. png, jpg, gif, webp, svg. |
| Live page | `![[Page name.html]]` alone on its line | Shows in a card of a fixed height, made smaller to fit. |
| Table | a pipe table | Always left-aligned, and the first column is bold: put the name of the row there. A picture in a cell does not show. Write a bar as `\|`. The note is often only 550 px wide, and a wider table is cut off: at most 4 columns, and the widest cell of each column about 55 letters when you add them up. Put options in the rows and move long remarks below the table. |
| Link to a note | `[[Note name]]` or `[[Note name\|words]]` | Also makes a line in the graph, so link the notes that this one is really about. |
| Link to a heading | `[[#The heading]]` | `[words](#the-heading)` goes nowhere. |
| Steps to tick | `- [ ] Step` | Only for what the operator does. |
| Code | a fence with its language | |

Folium shows these as raw text: front matter, HTML tags, Mermaid, math, footnotes, reference links. Draw a diagram as an SVG file.

## Pictures and pages

**Before you make an SVG or an HTML page, read [references/pictures-and-pages.md](references/pictures-and-pages.md)**: the dark colors, the text sizes that stay readable, what a page may do, and a starter for each.

- Numbers to compare: a chart, with the exact numbers in a table.
- Steps, parts or a cause: a diagram.
- Something on a screen: a real screenshot, cropped to what matters. Before and after are two pictures.
- Something to explore, turn or filter: a page.

Every picture shows real data or the real thing. A mockup of something not built yet uses examples, and its caption says so. No decoration.

## Before you send it

1. Run `python "${CLAUDE_PLUGIN_ROOT}/scripts/folium_check.py" "<note>"` and fix each problem. It checks the note, its links, and the pictures and pages that it embeds.
2. Look at each picture and page that you made: render it to an image and open it. Text that overlaps or is cut off is not in the check.
3. Read only the first screen. It must give the answer, and what the operator must do.
4. Send the note with the file-send tool, and its pages and pictures with it. Name the path of the note.
