# Roadmap

What's next for Jarvis, in order. The why is in [requirements.md](requirements.md).
Move items to **Done** when they ship.

## Direction
Duet reminds, sends the morning brief and tidies mail through its connectors
(Gmail, the iCloud MCP Bridge). Claude Code at a desktop does the real work
with Jarvis's skills. Jarvis shrinks to skills, the knowledge-base tooling
(`kb/`) and one small local tool, `publish`. The mail providers, scheduling and
delivery in today's server are on their way out.

## Next
1. **Duet trial** (a week): morning brief with preferences told to Duet; mail
   tidy with rules in Claude memory. Decide whether rules need
   `Jarvis/mail-rules.md` in iCloud Drive.
2. **Projects**: project note template (`projects/<name>.md` in the vault),
   `projects` skill (intake questions, weekly review, ranking), one Reminders
   list per project.
3. **Blog**: `blog` skill; trim the server to a `publish` tool with a write.as
   destination; an "add a post" instruction in the `zardeckidev` repo for the
   zardecki.dev handoff.
4. **Journal**: daily note template (`journal/YYYY-MM-DD.md`), `journal` skill,
   evening nudge from Duet.
5. **Documents**: `Records/` tree in iCloud Drive, `documents` skill.
6. **Weekly review** tying together projects, the mail digest and the journal.

## Then
- **Trim the server** to `publish`; retire `imap`, `gather`, `act`,
  `draft_reply`, `deliver`, `notify`, `discord`, `todofile`, `command`,
  scheduled runs, multi-agent setup and the `morning` and `mail-check`
  skills. Update AGENTS.md, the README and the other docs to match.
- **kb skills in the Claude Code plugin** instead of copies in each vault.
- **A check that tells me when the bridge is down.**

## Not doing
- Calendar and Reminders providers (`caldav`, `ics`, `eventkit`): the iCloud
  MCP Bridge serves them.
- A notes provider: Obsidian vaults are local files to Claude Code, and the
  kb covers asking and saving.
- Outlook (Graph), Todoist, an HTTP transport, other store providers.
- Git for vaults: Obsidian Sync only.

## Before the repo goes public
- The git history contains personal details from early development; publish
  from a fresh history or rewrite it.
- The name `jarvis` is likely taken on PyPI; pick a package name if publishing
  there.

## Done
- Core server, setup by contract, agent connection (Claude Code, Codex, pi).
- `imap` mail, `todofile` to-dos, `folder` store, `command`, `ntfy`, `discord`.
- Morning brief and mail-check workflows; scheduled runs.
- Live config reload in the server; parallel provider checks under agent timeouts.
- Requirements written (`docs/requirements.md`).
- knowhow folded in as `kb/`, Obsidian Sync only, with `journal/` and
  `projects/` in the vault rules.
