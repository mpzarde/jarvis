# Roadmap

What's next for Jarvis, roughly in order. Move items to **Done** when they ship.

## Next
### Calendars
- **`caldav` provider** for iCloud and other CalDAV calendars, with an app
  password like the mail accounts. Events overlapping the window, read one
  event. Works on any platform.
- **`ics` provider** for a published calendar link (read-only). This is the
  route for work calendars whose policy blocks adding the account or using its
  API, e.g. Outlook's "publish calendar" link, if the organization allows it.
- Then: the morning brief's must-dos come from real calendar events, not only
  invites found in mail.

### To-dos
- **`eventkit` provider** for Apple Reminders, macOS only (pyobjc, optional
  dependency). Reminders upgraded in iOS 13 or later are not available over
  CalDAV, so this only works on a Mac. Read, add, complete.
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
