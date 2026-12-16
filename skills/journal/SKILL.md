---
name: journal
description: Help the user with their daily journal in the personal vault (journal/YYYY-MM-DD.md), from the day's calendar and Reminders, and look back over a week of entries. Use when the user asks to write, start or add to today's journal entry, to help them journal, or for a journal look back.
---

# Journal

The journal is the user's. Daily notes live in the personal vault at
`journal/YYYY-MM-DD.md`. Paths come from Jarvis's `settings` tool (from a shell: `jarvis call settings`):
`kb.root.path` is the knowledge base, `kb.vault.path` the personal vault. If
the folder it names doesn't exist, run the `configure` skill first. The template is the vault's `templates/journal.md`:
What happened · What I worked on · How I feel · One thing for tomorrow.

## Rules
- Write only when asked, and only to **today's** entry (or the date the user
  names). Append; never rewrite or delete what's already there, and never
  touch past entries.
- Draft in the user's voice: first person, plain, short. Show the draft and
  write it only when they say so.
- "How I feel" is theirs alone: ask, never fill it in.
- No passwords, account or ID numbers in an entry.

## Help write today's entry
1. Read today's entry if it exists, so you only add what's missing.
2. Gather the day, through the iCloud MCP Bridge (and Google Calendar if
   connected): today's calendar events; reminders completed today; project
   notes whose `## Log` got a line today (`projects/`).
3. Ask two or three short questions about what isn't in the data: what
   happened that mattered, how they feel, one thing for tomorrow.
4. Draft the sections from the template. Show it. On yes, create the file
   from the template if needed and add the text under each heading.
5. If "one thing for tomorrow" is a task, offer to add it as a reminder due
   tomorrow (in a project's list if it belongs to one).
6. Add a line to the vault's `log.md`: `YYYY-MM-DD | journal | <date> entry`.

## Look back (weekly, or when asked)
1. Read the last seven entries (or the range asked).
2. Summarize in a few lines: what moved, recurring feelings or themes, what
   kept coming up in "one thing for tomorrow" and whether it happened.
3. List lasting things worth keeping in the wiki: decisions, people, ideas,
   lessons. Ask which to keep, then ingest those into wiki pages following the
   vault's `CLAUDE.md` (cite `(journal/YYYY-MM-DD.md)`). The entries stay as
   they are.
4. Offer to append a `## Week in review` section to the last entry of the
   week, with the summary. Only on yes.
