# Workflows

Who does what, and where things live. The reasons are in
[requirements.md](requirements.md).

| Workflow | Runs in | Uses | Lives in |
|---|---|---|---|
| Morning brief | Duet, 07:00 | iCloud MCP Bridge, Gmail | Duet's settings and Claude memory |
| Break reminders | Reminders (or Duet) | | a repeating reminder |
| Mail tidy | Duet | Gmail, bridge | rules in Claude memory |
| Journal | Obsidian; Claude Code helps | `journal` skill, bridge | `personal/journal/YYYY-MM-DD.md` |
| Projects | Claude Code; Duet shows the focus | `projects` skill, bridge | `personal/projects/<name>.md` + a Reminders list each |
| Blog | Claude Code | `blog` skill, `publish` tool, bridge for photos | write.as and Snap.as; zardecki.dev via its repo |
| Photos on 500px | Claude Code prepares; I upload | `500px` skill, bridge | 500px |
| Knowledge base | Claude Code | `kb-*` skills | the vaults |
| Documents | Claude Code | `documents` skill | iCloud Drive `Records/` |
| Weekly review | Claude Code, prompted by Duet | `weekly-review` skill | journal, project notes, Reminders |

`personal/` is the personal vault in the knowledge base (`~/Documents/knowhow`).

## Telling Duet
Duet is set up by talking to it; it keeps preferences in Claude memory. These
are the things to tell it once. Change any of them the same way.

**Morning brief** (07:00):
> Every morning at 7, send me a brief. First call the iCloud bridge's
> `bridge_status`; if it fails or a service is disconnected, start the brief
> with "iCloud bridge down: calendars and reminders not included" and go on
> with what you can reach. Then: today's calendar events; reminders due today
> or overdue; the high-priority reminder in my project lists (that's my focus
> project's next action); and mail that needs me today. Keep it short.

**Mail tidy:**
> When you check my mail, move mail that matches my mail rules without
> asking: junk to the junk folder, the rest to the archive. Never delete.
> Leave everything else alone. When I say "filter out mail like this" or
> "this wasn't junk", turn it into a rule and remember it. Every Friday,
> send me a digest of what you moved and why.

**Evening journal nudge** (e.g. 21:00):
> Every evening at 9, remind me to write my journal in Obsidian, with one line
> on what's on my calendar tomorrow.

**Weekly review** (Friday or Sunday):
> Every Sunday at 10, remind me to do my weekly review in Claude Code.

**Breaks:** a repeating reminder in Reminders ("Stand up and stretch",
every 90 minutes, 09:00 to 17:00 on weekdays) is enough; or ask Duet.

## Mail rules: memory first, a file if needed
Rules start in Claude memory. If they turn out too fuzzy, keep them in one
file, `Jarvis/mail-rules.md` in iCloud Drive, one rule per line:
match · action · reason · date added · example. Then tell Duet "sort my mail
by Jarvis/mail-rules.md and add new rules there". Duet reads it through the
bridge. Writing to it needs the bridge's write tools; without them, Duet adds
rules to memory and Claude Code copies them into the file during the weekly
review. The trial in the roadmap decides which way.

## The bridge being down
The gateway Mac runs the iCloud MCP Bridge. When it's off, iCloud data goes
dark for Duet and Claude Code. The morning brief says so (above), and the
skills say which steps they couldn't do. A check that alerts on its own,
without waiting for the brief, belongs with the bridge (its repo), not here.

## Projects and the focus
Each project has a note (`projects/<name>.md`: goal, why, done, deadline,
milestones, log) and a Reminders list of next actions. The focus project's
next action is the only high-priority reminder in the project lists, which is
how Duet's brief finds it. The `projects` skill sets it; the weekly review
revisits it.

## Templates
Each vault has Obsidian templates in `templates/` (`journal.md`,
`project.md`). In Obsidian: Settings → Core plugins → Templates, folder
`templates`; for daily notes, Daily notes → folder `journal`, format
`YYYY-MM-DD`, template `templates/journal`.
