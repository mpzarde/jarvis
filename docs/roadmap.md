# Roadmap

What's next for Jarvis, in order. The why is in [requirements.md](requirements.md).
Move items to **Done** when they ship.

## Direction
Duet reminds, sends the morning brief and tidies mail through its connectors
(Gmail, the iCloud MCP Bridge). Claude Code at a desktop does the real work
with Jarvis's skills. Jarvis is skills, the knowledge-base tooling (`kb/`) and
one small local tool, `publish`, shipped as a Claude Code plugin.

## Next
1. **Duet trial** (a week): tell Duet the morning brief, mail tidy, journal
   nudge and weekly review reminder ([workflows.md](workflows.md)). Decide
   whether mail rules need `Jarvis/mail-rules.md`, and whether Duet archives
   and junks on its own.
2. **Try each skill for real** and tune it: start the three projects with
   `projects`, a journal entry, a weekly review, file the first documents.
3. **First post with pictures** through `publish`, and a first photo through the
   `500px` skill (turn on **Allow export** for Photos in the bridge).

## Then
- **A bridge-down alert** that doesn't wait for the morning brief: a check
  on the gateway, in the bridge's repo.
- **Clean up old vault skill copies** (`<vault>/.claude/skills/`) once the
  plugin is installed everywhere; `setup-kb.sh` points them out.
- **Write tools in the bridge** for iCloud Drive (needed for `mail-rules.md`
  edits by Duet, and filing documents from Linux).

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
- `publish` uploads a post's local pictures to Snap.as, without metadata; a
  `500px` handoff skill (0.5).
- First write.as post.
- Settings in the config (`[kb]`, `[documents]`, blogs) behind `settings` and
  `configure` tools and a `configure` skill that asks for them, so Claude and
  pi share them; kb tooling ships in the package (`jarvis setup kb`) (0.3).
- `jarvis connect claude|claude-desktop|pi`, with skills where the agent loads
  them (0.2.2).
- Skills: `projects`, `journal`, `blog`, `documents`, `weekly-review`, with
  journal and project templates in each vault (0.2).
- Server trimmed to `publish` with a `writeas` provider and `jarvis setup
  login`; mail, calendar, to-do, store, delivery, scheduled runs, multi-agent
  setup and the `morning` and `mail-check` skills retired (0.2).
- Claude Code plugin and marketplace (`.claude-plugin/`); kb skills ship in it
  as `kb-ingest`, `kb-ask`, `kb-lint`, `kb-import` instead of per-vault copies.
- Duet instructions for the brief, mail tidy, journal nudge, weekly review and
  bridge status ([workflows.md](workflows.md)).
- "Adding a blog post" instructions in the `zardeckidev` repo.
- Core server, setup by contract, agent connection (Claude Code, Codex, pi).
- `imap` mail, `todofile` to-dos, `folder` store, `command`, `ntfy`, `discord`.
- Morning brief and mail-check workflows; scheduled runs.
- Live config reload in the server; parallel provider checks under agent timeouts.
- Requirements written (`docs/requirements.md`).
- knowhow folded in as `kb/`, Obsidian Sync only, with `journal/` and
  `projects/` in the vault rules.
