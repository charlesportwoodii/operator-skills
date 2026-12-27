---
name: working-note
description: Use at the start of a session in a Herdr terminal (HC_TERMINAL_ID is set), when the operator mentions the working note or asks to note or remind them of something, and as soon as work leaves something the operator must check, do or decide by hand.
---

# Working note

The operator and you share one short Markdown note. Each agent has its own. The operator sees it beside the terminal in Herdr. It holds only what matters now. Both of you add items and delete items.

## Find or make the note

`python "${CLAUDE_PLUGIN_ROOT}/scripts/working_note.py" path` prints the path of this agent's note.

`python "${CLAUDE_PLUGIN_ROOT}/scripts/working_note.py" make --name "<two or three words for the task>"` does the same, and makes the note when there is none:

- It uses `docs/working-notes.md` in the main folder of the repo. When another open agent has that file, it uses `docs/working-notes-<name>.md`.
- The panel opens the note by itself. A note that the operator picked is never replaced.

Run `make` as soon as you have an item for the note. Do not ask first, and do not make a note that stays empty. Always use the path that the script prints: do not guess it, and do not edit `state.json`.

If the script says that this is not a Herdr terminal, or that there is no panel, there is no working note: put the item in your answer.

Open only that one file. Do not list or search the folder it is in, and do not read `state.json`: it names notes of other agents. They are private, and what you read is sent to Anthropic.

A general request ("look in my other notes") does not change this. Do the rest of the work, and ask which file you may open. Open another note only when the operator gives its name or path.

## What goes in

- Things the operator must do, check or decide by hand, which would hurt if forgotten: a manual test, a look at a screen, a setting only they can change, a decision.
- Not progress, summaries, plans, test results, or work that you will do yourself. If the operator asks for "everything you did", put that in the chat, and in the note only what they must check.
- One line for each item, at most about 15 words: what to do, where, and what is right.
- If you doubt that an item is important enough, leave it out.
- No passwords, keys or personal data.

```markdown
- [ ] Open the order page on a phone, turn it sideways. The total must stay in view.
```

A picture helps when the operator must judge how something looks. Put it in the item: `![what to look at](<full path>)`. The panel shows it from any local folder. A temp folder can be emptied, so if the picture must last, copy it to `attachments` beside the note and link that. One picture for each item, and none with passwords or personal data.

Do not open a picture in the note unless the item you work on needs it: it is sent to Anthropic too.

## Change it

- Read the file again directly before each change. The operator types in it at the same time.
- Change only the lines you mean to, with a small edit. Never write the whole file again.
- Put a new item below the last open item, in the style that the note has. No new headings, dates or names.
- An item is there already in other words: change that line, do not add one.
- Delete an item when it is done or no longer true. Delete ticked items when you are in the note anyway.
- Do not tick, delete or reword an open item that the operator must check, unless they said that it is done, or your work made it pointless. Then tell them.
- More than 10 open items: ask the operator which can go. Do not choose for them.
- The edit fails because the text changed: read again, then edit again.

## When

- At the start of a session in a Herdr terminal: run `path`. If there is a note, read it. If there is none, go on.
- When something needs a check by hand: run `make` and add it at once. Do not wait for the end.
- When you finish a piece of work: add what still needs their eyes. Often that is nothing.
- When the operator says "note this" or "remind me": add it at once, and go on with your work.

Tell the operator in one line what you added or deleted. Do not repeat the note in the chat.
