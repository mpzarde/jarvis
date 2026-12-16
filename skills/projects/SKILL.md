---
name: projects
description: Start, review and prioritize the user's personal projects (writing fiction, Big Red Country, simpler digital living, and new ones). Keeps a project note per project in the personal vault and a Reminders list of next actions per project, so Duet's morning brief shows the focus. Use when the user starts a new project, asks where a project stands, logs progress, asks what to work on, or asks for a project or weekly review.
---

# Projects

Each project has two homes:
- **A project note** in the personal vault: `projects/<name>.md`. Goal, why,
  what done looks like, deadline, milestones, a progress log. The vault is
  `<kb root>/personal`; the kb root is the folder named under "Knowledge base"
  in `~/.claude/CLAUDE.md` (usually `~/Documents/knowhow`). The template is the
  vault's `templates/project.md`.
- **A Reminders list** named after the project (the note's `list:`), holding
  its next actions, through the iCloud MCP Bridge (`list_reminders`,
  `create_reminder`, `update_reminder`, `create_reminder_list`). Duet sees the
  same lists, so the morning brief can show them.

The **focus** project is the one the user is pushing this week. Its single next
action has priority **high**; no other reminder in a project list does. Duet's
brief shows that reminder as the day's project step. The focus is also in the
note's frontmatter (`focus: true`), on one project only.

The notes are the user's own. Write them only as this skill says, after the
user agrees to what you'll write: fill a new note, append to `## Log`, tick or
add milestones, change `status`, `focus` or `next`. Never rewrite or delete
log entries or the user's own text.

## Start a project
Ask, one or two at a time, in plain words; accept short answers:
1. What is it, in a sentence? A short name for it?
2. Why does it matter to you now?
3. What does done look like, so you'd know you're finished?
4. Any deadline, hard or soft?
5. What are the big steps (3 to 6 milestones)?
6. What's the very next physical action, something doable in under an hour?

Then:
- Show the note you'll write, filled from the template, and the Reminders list
  name. On yes, write `projects/<kebab-name>.md` and create the list (check
  `list_reminder_lists` first; reuse a list with the same name).
- Add the next action to the list as a reminder.
- Ask whether it becomes the focus now; if so, see "Set the focus".
- Add a line to the vault's `log.md`: `YYYY-MM-DD | projects | started <name>`.

## Where does a project stand
Read the note, its Reminders list (open and recently completed), and, if they
exist, its page in `wiki/projects/` and open handoff notes in `handoffs/`.
Answer in a few lines: goal, last progress, next action, anything blocked,
days to the deadline.

## Log progress
When the user says what they did ("wrote 2,000 words on chapter 3"), append
a dated line under `## Log`. If it finishes a milestone, tick it. If it
finishes the next action, complete that reminder and ask what the next one is.

## Set the focus
- Set `focus: true` on the chosen note and `focus: false` on the others.
- In Reminders: priority `high` on the focus project's next action, `none` on
  every other project list's high-priority reminder. Leave other priorities
  alone.

## Rank: what to work on
When asked what to work on, or in the weekly review, weigh each active project
by, in this order:
1. A deadline in the next two weeks.
2. Something that's blocking other people or other projects.
3. The user's energy and interest this week (ask, don't guess).
4. Momentum: a project that moved last week is cheaper to keep moving.
5. Neglect: a project idle for three weeks or more needs a decision (keep,
   pause or drop), not silent carrying.

Propose one focus and a next action per active project, with a sentence of
reasoning each. The user decides. Then apply it: "Set the focus", and add or
update each project's next action in its list.

## Weekly review
The `weekly-review` skill runs this as one part of a bigger review. On its own,
"review my projects" goes through each active project: what moved (log,
completed reminders since last week), what's blocked, the deadline, and the
user's energy for it. Then rank, as above, and append a dated `Review:` line to
each note's log.

## Status
`status:` is `active`, `paused`, `done` or `dropped`. Paused and dropped
projects keep their note; their Reminders list stays but gets no high
priority. Done: tick the last milestone, log it, ask whether to archive the
Reminders list's open items (complete them, don't delete them).

## Rules
- Never delete a note, a log line, a reminder or a list. Complete, pause or
  mark done instead.
- One focus at a time.
- If the bridge is unreachable (`bridge_status` fails), update the note and
  say which Reminders changes are still to do.
