---
name: weekly-review
description: Run the user's weekly review in Claude Code - last week's journal, mail Duet tidied, projects and this week's focus, upcoming deadlines and renewals. Use when the user asks for their weekly review, to plan the week, or to look back at the week.
---

# Weekly review

A Duet reminder (Friday or Sunday) prompts it; the user runs it here, at a
desktop. It takes 15 to 30 minutes. Go section by section, keep each short,
and let the user steer. Write nothing until they agree to it.

## 1. Look back: the journal
Follow the `journal` skill's "Look back" for the last seven days. Keep the
summary to a few lines; offer to ingest lasting things.

## 2. Mail Duet moved
Ask the user to paste Duet's weekly mail digest, or, if it was mailed to them,
find it with the Gmail connector (search for the latest digest from the last
week). Go through it together: anything moved wrongly becomes a correction.
Duet keeps mail rules in Claude memory (or `Jarvis/mail-rules.md` in iCloud
Drive if that's been set up), so phrase each correction as a sentence the
user can tell Duet ("mail from X is never junk"), or, for the file, as a rule
line: match · action · reason · date added · example.

## 3. Projects
Follow the `projects` skill's "Weekly review": what moved, what's blocked,
deadlines, energy; rank; the user picks the focus; set it and each project's
next action in Reminders.

## 4. The week ahead
Through the iCloud MCP Bridge (and Google Calendar if connected):
- Events in the next seven days that need preparation.
- Reminders due in the next fourteen days, including the `Renewals` list.
- Deadlines from project notes in the next four weeks.
Point out clashes and anything that needs a reminder it doesn't have; add
reminders the user asks for.

## 5. Close
- A few lines: this week's focus and its next action, what to prepare, what
  was decided.
- Offer to append it as `## Week ahead` to today's journal entry.
- Add a line to the vault's `log.md`: `YYYY-MM-DD | projects | weekly review`.
