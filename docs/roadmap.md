# Roadmap

What's next for Jarvis, roughly in order. Move items to **Done** when they ship.

## Next
### Calendars and Reminders: not Jarvis's job
Jarvis doesn't read calendars or Apple Reminders itself. The iCloud MCP Bridge
(`../master-mcp`) already serves every calendar account the Mac syncs, plus
Reminders, through EventKit. The planned `caldav`, `ics` and `eventkit`
providers are dropped. Calendar invites that arrive by mail still count as
events (`meta.invite`).

### To-dos
- **`todoist` provider** (REST API, token): only if someone uses Todoist.
- `todofile` is built: a JSON or Markdown file of tasks.

### Notes
- **`notesfolder` provider**: a folder of `.md`/`.txt` files, including an
  Obsidian vault. List notes changed in the window, read, search, add a note
  or append to one (old versions kept). Obsidian specifics (daily-note folder,
  `[[links]]`) as options, not a separate type.
- **`notes` skill**: "what did I write about X", "add this to today's note",
  recent notes in the brief.
- Today, notes can already come from any program that prints them as JSON
  (the `command` provider), read-only. The built-in provider avoids writing and
  maintaining such a script, and can write notes.

## Later
- **Act mode in practice**: decide when the brief and mail check may move mail
  for real, after a stretch of suggest-mode runs.
- **Outlook through Microsoft Graph** (mail, calendar, to-do) where the
  organization allows it.
- **HTTP transport**, so agents on other machines can share one Jarvis server.
- **Store providers** beyond a local folder (e.g. a knowledge base).
- Draft replies: when a draft is returned, remind the user that deleting a
  conversation in Gmail also deletes the message the draft answers.

## Before the repo goes public
- The git history contains personal details from early development; publish
  from a fresh history or rewrite it.
- The name `jarvis` is likely taken on PyPI; pick a package name if publishing
  there.

## Not yet tested for real
Covered by tests with fakes, still to be run against the real thing:
- An installed schedule (launchd, systemd or cron) and an unattended agent run,
  for each agent (`codex exec` may ask for approval before using MCP tools).
- ntfy and Discord against the real services.
- A reply actually sent (the `send_known` path).

## Done
- Core server, setup by contract, agent connection (Claude Code, Codex, pi).
- `imap` mail (Gmail, iCloud, Fastmail, any IMAP): read, archive, junk, send to
  named destinations, reply drafts.
- `todofile` to-dos with `add_todo`; `folder` store; `command` for any JSON source.
- `notify` category with `ntfy`; `discord` messenger.
- Morning brief and mail-check workflows, with shared mail preferences.
- Scheduled runs (`jarvis setup schedule`, `jarvis run`).
- Live config reload in the server; parallel provider checks under agent timeouts.
